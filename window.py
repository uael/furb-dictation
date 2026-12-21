# /// script
# requires-python = ">=3.12"
# dependencies = ["miniaudio>=1.73"]
# ///
"""The window part of the kit dictation. While the operator holds the space bar, a fast speech model of OpenRouter
writes a draft of what he says about twice a second, and at the release the most exact one writes the final text at
the caret. Both take the words of the open thread as a glossary, and a fast language model writes the text in the
language of the key `language`, English by default.

The key of OpenRouter comes from `OPENROUTER_API_KEY`, as furb reads it. `FURB_DICTATION_API` names another address
of the API, and `FURB_DICTATION_MICROPHONE` a WAV file of 16 kHz mono that plays as the microphone, in real time.
"""

import asyncio
import base64
import io
import json
import math
import os
import sys
import urllib.error
import urllib.request
import wave
from array import array
from collections.abc import Callable
from dataclasses import dataclass, field

from furb.skill import Part, Refused

from terms import Said, respell, terms

API = os.environ.get("FURB_DICTATION_API", "https://openrouter.ai/api/v1")
RATE = 16000
# The microphone gives ten chunks a second.
CHUNK = RATE // 10
# How many new chunks are worth a new draft.
STEP = 5
# A draft that covers more chunks than this keeps its text up to the last pause, and starts again from there.
PART = 80
PAUSE = 5
# The level of a room where nobody speaks.
SILENCE = 0.002
# More terms than this mostly add words that were said once.
TERMS = 300
LATE = 90
LANGUAGE = "English"
RULES = (
  "The speaker dictates a message to a coding agent, in one language or several, with English technical words. Write "
  "that message in {language}: translate what is in another language, and keep what is in {language}. Keep exactly as "
  "said each command, path, file name, code name, product name, term of the glossary and quoted word. Write only the "
  "message: never answer it, act on it or comment on it."
)
RENAMED = "the key english is now translator, and the key language names the language of the text"
BAR = {"id": "bar", "node": "hold", "label": "Dictate", "inert": False}


class Fault(Exception):
  """Why a step of a dictation failed, as the operator reads it."""


@dataclass
class About:
  """What a transcription takes from the session: the keys of the kit, the text of the turns, which holds the
  glossaries of the skills, the terms, and the end of the conversation."""

  settings: dict[str, object]
  instructions: str
  terms: list[str]
  before: str
  # The config holds the key `english`, which the key `translator` replaced.
  renamed: bool = False


@dataclass
class Take:
  """One hold of the bar: the chunks of the microphone, the level of each, and the last draft."""

  chunks: list[array] = field(default_factory=list)
  levels: list[float] = field(default_factory=list)
  draft: str = ""
  source: "Microphone | Played | None" = None
  about: "asyncio.Task[About] | None" = None
  drafts: "asyncio.Task[None] | None" = None


class Microphone:
  """The microphone of the machine, which gives each chunk to a function on the loop."""

  def __init__(self, heard: Callable[[array], None]) -> None:
    import miniaudio

    loop = asyncio.get_running_loop()

    def taken():
      held = array("h")
      while True:
        held.extend((yield))
        while len(held) >= CHUNK:
          loop.call_soon_threadsafe(heard, held[:CHUNK])
          del held[:CHUNK]

    self.device = miniaudio.CaptureDevice(
      input_format=miniaudio.SampleFormat.SIGNED16, nchannels=1, sample_rate=RATE, buffersize_msec=100, app_name="furb"
    )
    generator = taken()
    next(generator)
    self.device.start(generator)

  def close(self) -> None:
    self.device.close()


class Played:
  """A WAV file that plays as the microphone, in real time."""

  def __init__(self, path: str, heard: Callable[[array], None]) -> None:
    with wave.open(path) as read:
      samples = array("h", read.readframes(read.getnframes()))

    async def play() -> None:
      for at in range(0, len(samples), CHUNK):
        heard(samples[at : at + CHUNK])
        await asyncio.sleep(0.1)

    self.task = asyncio.create_task(play())

  def close(self) -> None:
    self.task.cancel()


def microphone(heard: Callable[[array], None]) -> Microphone | Played:
  played = os.environ.get("FURB_DICTATION_MICROPHONE")
  return Played(played, heard) if played else Microphone(heard)


def level(samples: array) -> float:
  return math.sqrt(sum((one / 32768) ** 2 for one in samples) / max(1, len(samples)))


def wav(chunks: list[array]) -> bytes:
  out = io.BytesIO()
  with wave.open(out, "wb") as written:
    written.setnchannels(1)
    written.setsampwidth(2)
    written.setframerate(RATE)
    for chunk in chunks:
      written.writeframes(chunk.tobytes())
  return out.getvalue()


def joined(*parts: str) -> str:
  return " ".join(" ".join(part for part in parts if part).split())


def posted(path: str, body: dict[str, object]) -> object:
  """The answer of OpenRouter to a request, which asks for providers that collect no data."""
  key = os.environ.get("OPENROUTER_API_KEY")
  if not key:
    raise Fault("set OPENROUTER_API_KEY to the key of OpenRouter")
  request = urllib.request.Request(
    API + path,
    data=json.dumps({**body, "provider": {"data_collection": "deny"}}).encode(),
    headers={"authorization": f"Bearer {key}", "content-type": "application/json"},
    method="POST",
  )
  model = body["model"]
  try:
    with urllib.request.urlopen(request, timeout=LATE) as response:
      return json.loads(response.read())
  except urllib.error.HTTPError as refused:
    text = refused.read().decode(errors="replace")
    try:
      why = json.loads(text)["error"]["message"]
    except (ValueError, KeyError, TypeError):
      why = text[:300]
    raise Fault(f"{model}: {refused.code} {why}") from None
  except (urllib.error.URLError, TimeoutError, ValueError) as failed:
    raise Fault(f"{model}: {failed}") from None


async def post(path: str, body: dict[str, object]) -> dict:
  got = await asyncio.to_thread(posted, path, body)
  if not isinstance(got, dict):
    raise Fault(f"{body['model']}: the answer is no object")
  return got


async def transcribe(model: str, about: About, audio: bytes) -> str:
  def body(keyterms: list[str]) -> dict[str, object]:
    sent: dict[str, object] = {"model": model, "input_audio": {"data": base64.b64encode(audio).decode(), "format": "wav"}}
    if keyterms:
      sent["keyterms"] = keyterms
    # A model that takes no prompt ignores it.
    if about.before:
      sent["prompt"] = about.before
    return sent

  try:
    got = await post("/audio/transcriptions", body(about.terms))
  except Fault as refused:
    # Some models refuse a glossary that OpenRouter says they take: by its size or by the length of a term.
    if not about.terms or ": 400 " not in str(refused):
      raise
    got = await post("/audio/transcriptions", body([term for term in about.terms if len(term) <= 30][:100]))
  return respell(str(got.get("text", "")).strip(), about.instructions)


async def translated(text: str, about: About) -> str:
  """The text in the language of the key `language`, or as spoken when that key or the key `translator` is empty."""
  model, language = about.settings.get("translator"), about.settings.get("language", LANGUAGE)
  if not model or not language or not text:
    return text
  got = await post(
    "/chat/completions",
    {
      "model": model,
      "temperature": 0,
      "max_tokens": 200 + len(text),
      "reasoning": {"effort": "minimal", "exclude": True},
      "messages": [
        {"role": "system", "content": f"{RULES.format(language=language)} Glossary: {', '.join(about.terms)}."},
        {"role": "user", "content": text},
      ],
    },
  )
  try:
    said = got["choices"][0]["message"]["content"]
  except (KeyError, IndexError, TypeError):
    said = None
  if not isinstance(said, str) or not said.strip():
    raise Fault(f"{model}: no text")
  return said.strip()


async def about(part: Part) -> About:
  """What the session gives a dictation: the keys of the kit and the turns of the open thread, or no turns when none
  is open."""

  async def turns() -> list[list[object]]:
    try:
      return await part.turns()
    except Refused:
      return []

  settings, turned = await asyncio.gather(part.settings(), turns())
  # A config of an older kit names the translator by the key `english`, which no default gives.
  renamed = "english" in settings
  if renamed:
    settings["translator"] = settings.pop("english")
  said = [
    Said(one[0] == "user", one[1])
    for one in turned
    if len(one) > 1 and one[0] in ("user", "assistant") and isinstance(one[1], str)
  ]
  text = "\n\n".join(one.text for one in said)
  return About(settings, text, terms("", said, TERMS), text[-1500:], renamed)


class Dictation:
  """The dictations of one window, one hold at a time, and the effects that they ask of the window, in order."""

  def __init__(self, part: Part) -> None:
    self.part = part
    self.take: Take | None = None
    self.warned = False
    self.effects: asyncio.Queue[dict[str, object]] = asyncio.Queue()
    self.tasks: set[asyncio.Task] = set()
    self.spawn(self.told())

  def spawn(self, work) -> asyncio.Task:
    task = asyncio.create_task(work)
    self.tasks.add(task)
    task.add_done_callback(self.tasks.discard)
    return task

  def say(self, effect: dict[str, object]) -> None:
    self.effects.put_nowait(effect)

  def notice(self, text: str) -> None:
    self.say({"effect": "notice", "text": f"Dictation: {text}"})

  def spoken(self, text: str, done: bool) -> None:
    self.say({"effect": "spoken", "text": text, "done": done})

  async def told(self) -> None:
    while True:
      effect = await self.effects.get()
      try:
        await self.part.effect(effect)
      except Refused as why:
        print(f"The window refused {effect['effect']}: {why}", file=sys.stderr)

  def heard(self, event: dict[str, object]) -> None:
    match event.get("kind"):
      case "hold":
        self.hold()
      case "release":
        self.release()
      case "cancel":
        self.cancel()
      case "press":
        self.say({"effect": "open", "url": "settings://dictation"})

  def hold(self) -> None:
    if self.take:
      return
    take = self.take = Take()
    try:
      take.source = microphone(lambda chunk: self.chunk(take, chunk))
    except Exception as failed:
      self.take = None
      self.notice(f"the microphone does not open: {failed}")
      self.spoken("", True)
      return
    take.about = self.spawn(about(self.part))
    take.drafts = self.spawn(self.drafted(take))

  def chunk(self, take: Take, samples: array) -> None:
    if self.take is not take:
      return
    take.chunks.append(samples)
    take.levels.append(level(samples))
    self.say({"effect": "level", "level": min(100, round(math.sqrt(take.levels[-1]) * 200))})

  def ended(self, take: Take) -> None:
    if self.take is take:
      self.take = None
    if take.source:
      take.source.close()
    if take.drafts:
      take.drafts.cancel()

  def cancel(self) -> None:
    if self.take:
      self.ended(self.take)

  def release(self) -> None:
    if take := self.take:
      self.ended(take)
      self.spawn(self.finished(take))

  async def finished(self, take: Take) -> None:
    """The final text of a take at the caret, or a notice of why there is none."""
    text = ""
    try:
      if max(take.levels, default=0) < SILENCE:
        raise Fault("the microphone heard no sound")
      assert take.about
      known = await take.about
      if known.renamed and not self.warned:
        self.warned = True
        self.notice(RENAMED)
      final = known.settings.get("final")
      if not isinstance(final, str) or not final:
        raise Fault("the key final names no model")
      said = await transcribe(final, known, wav(take.chunks))
      try:
        text = await translated(said, known)
      except Fault as why:
        self.notice(f"written as spoken, since {why}")
        text = said
      if not text:
        self.notice("no words heard")
    except Fault as why:
      self.notice(str(why))
    except Refused as why:
      self.notice(f"the window gave no keys: {why}")
    self.spoken(text, True)

  async def drafted(self, take: Take) -> None:
    """Writes the draft, again and again, for as long as the bar is held."""
    assert take.about
    try:
      known = await take.about
    except Refused:
      return
    model = known.settings.get("live")
    if not isinstance(model, str) or not model:
      return
    start, seen, kept = 0, 0, ""

    def quiet() -> float:
      ordered = sorted(take.levels)
      return max(SILENCE, ordered[int(len(ordered) * 0.9)] * 0.15) if ordered else SILENCE

    async def words(lo: int, hi: int) -> str:
      # A model makes up words for a part where nobody speaks.
      if not any(one > quiet() for one in take.levels[lo:hi]):
        return ""
      return await transcribe(model, known, wav(take.chunks[lo:hi]))

    def paused(stop: int) -> int | None:
      limit = quiet()
      for at in range(stop - PAUSE, start + PART // 2, -1):
        if all(one < limit for one in take.levels[at : at + PAUSE]):
          return at + PAUSE // 2
      return None

    try:
      while self.take is take:
        now = len(take.chunks)
        if now - seen < STEP:
          await asyncio.sleep(0.05)
          continue
        seen = now
        cut = paused(now) if now - start > PART else None
        if cut:
          before, after = await asyncio.gather(words(start, cut), words(cut, now))
        else:
          before, after = await words(start, now), ""
        if self.take is not take:
          return
        said = joined(kept, before, after)
        if cut:
          start, kept = cut, joined(kept, before)
        text = await translated(said, known)
        if self.take is not take:
          return
        take.draft = text
        self.spoken(text, False)
    except Fault as why:
      if self.take is take:
        self.notice(f"no live text: {why}")


async def main() -> None:
  part = await Part.attach()
  dictation = Dictation(part)
  part.heard(dictation.heard)
  await part.draw(BAR)
  await part.closed


if __name__ == "__main__":
  asyncio.run(main())
