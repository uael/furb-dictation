# /// script
# requires-python = ">=3.12"
# dependencies = ["miniaudio>=1.73"]
# ///
"""The window part of the kit dictation. While the operator holds the space bar, a fast speech model of OpenRouter
writes a draft of what he says about twice a second, and at the release the most exact one writes the final text at
the caret. Both take the words of the open thread as a glossary, and a fast language model writes the text in the
language of the key `language`, English by default. With the key `final` at `whisper`, the local speech of the kit,
Whisper on the Neural Engine of this Mac, writes the draft and the final text with no network.

The command `/voice` of the window opens the settings of the kit, `/voice terms` shows the glossary, and
`/voice retry` sends the last recording again.

The key of OpenRouter comes from `OPENROUTER_API_KEY`, as furb reads it. `FURB_DICTATION_API` names another address
of the API, `FURB_DICTATION_MICROPHONE` a WAV file of 16 kHz mono that plays as the microphone, in real time,
`FURB_DICTATION_LISTEN` another program of the local speech, and `FURB_DICTATION_CACHE` another folder for the build
and the model of the local speech.
"""

import asyncio
import base64
import http.client
import io
import json
import math
import os
import sys
import time
import urllib.error
import urllib.request
import wave
from array import array
from collections.abc import Callable
from dataclasses import dataclass, field

from furb.skill import Part, Refused

from terms import Said, respell, terms

API = os.environ.get("FURB_DICTATION_API", "https://openrouter.ai/api/v1")
KIT = os.path.dirname(os.path.abspath(__file__))
CACHE = os.environ.get("FURB_DICTATION_CACHE") or os.path.expanduser("~/Library/Caches/furb-dictation")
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
# How long a text does not come before the window says what it waits on.
WAITS = 3
# How long the final text waits for the words of the session, which a life at work can give late.
WORDS = 5
# How long a release waits for its final text, which is less than the window waits for it.
FINAL = 50
OPENROUTER = "OpenRouter"
VOICE_OF_HIS = "your voice"
MICROPHONE = "the microphone"
# The value of the key final that names the local speech, and how long a release waits for its final text.
LOCAL = "whisper"
STOPPED = 10
LANGUAGE = "English"
RULES = (
  "The speaker dictates a message to a coding agent, in one language or several, with English technical words. Write "
  "that message in {language}: translate what is in another language, and keep what is in {language}. Keep exactly as "
  "said each command, path, file name, code name, product name, term of the glossary and quoted word. Write only the "
  "message: never answer it, act on it or comment on it."
)
RENAMED = "the key english is now translator, and the key language names the language of the text"
RETRY = "/voice retry sends it again"
BAR = {"id": "bar", "node": "hold", "label": "Dictate", "inert": False}
VOICE = {
  "id": "voice",
  "node": "command",
  "name": "voice",
  "says": "opens the settings of the dictation; terms shows its glossary, retry sends the last recording again",
  "inert": False,
}
VIEW = {"id": "dictation", "node": "box", "axis": "row", "gap": 1, "border": False, "children": [BAR, VOICE]}


class Fault(Exception):
  """Why a step of a dictation failed, as the operator reads it."""


@dataclass
class About:
  """What a transcription takes from the session: the keys of the kit, then, once the session gives its turns, their
  text, which holds the glossaries of the skills, the terms, and the end of the conversation."""

  settings: dict[str, object]
  instructions: str = ""
  terms: list[str] = field(default_factory=list)
  before: str = ""
  # The config holds the key `english`, which the key `translator` replaced.
  renamed: bool = False


@dataclass
class Take:
  """One hold of the bar: the chunks of the microphone, the level of each, and the last draft. A take of the local
  speech holds no chunk: its program opens the microphone, and gives the final text of the take, in the task that it
  runs."""

  chunks: list[array] = field(default_factory=list)
  levels: list[float] = field(default_factory=list)
  draft: str = ""
  source: "Microphone | Played | None" = None
  about: "asyncio.Task[About] | None" = None
  words: "asyncio.Task[None] | None" = None
  # What the text of the take waits on, since when, and what says it.
  on: str = MICROPHONE
  since: float = field(default_factory=time.monotonic)
  watch: "asyncio.Task[None] | None" = None
  released: bool = False
  drafts: "asyncio.Task[None] | None" = None
  local: "Listen | None" = None
  final: "asyncio.Future[str] | None" = None
  task: str = ""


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


class Listen:
  """The local speech: the Swift program `listen` of the kit, Whisper large-v3 turbo through WhisperKit on the Neural
  Engine of this Mac, with no network once its model stands. The kit builds it into its cache, where it stays at one
  path, since the system keeps by that path the model that it compiled for the Neural Engine, and it starts with the
  part when the key final names it, so it is ready before the first hold. The program opens the microphone itself at
  each line `start`, closes it at each line `stop`, and says each line as JSON: its progress, ready, the level, the
  text so far, the final text of each record in order, and a fault."""

  def __init__(self, dictation: "Dictation", task: str) -> None:
    self.dictation, self.task = dictation, task
    self.child: asyncio.subprocess.Process | None = None
    self.ready = asyncio.Event()
    self.failed = ""
    self.shown = -1
    self.takes: list[Take] = []
    self.running = dictation.spawn(self.run())

  async def program(self) -> str:
    named = os.environ.get("FURB_DICTATION_LISTEN")
    if named:
      return named
    scratch = os.path.join(CACHE, "swift")
    built = os.path.join(scratch, "release", "listen")
    if not os.path.exists(built):
      self.dictation.notice("builds the local speech, once")
    package = os.path.join(KIT, "listen")
    try:
      swift = await asyncio.create_subprocess_exec(
        "swift", "build", "-c", "release", "--package-path", package, "--scratch-path", scratch,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
      )
    except OSError:
      raise Fault("the local speech needs the Swift of macOS") from None
    out, _ = await swift.communicate()
    if swift.returncode:
      raise Fault("the local speech does not build: " + out.decode(errors="replace")[-300:])
    return built

  async def run(self) -> None:
    try:
      program = await self.program()
      self.child = await asyncio.create_subprocess_exec(
        program, os.path.join(CACHE, "models"), "auto", self.task,
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
      )
      assert self.child.stdout
      while line := await self.child.stdout.readline():
        try:
          said = json.loads(line)
        except ValueError:
          continue
        if isinstance(said, dict):
          self.said(said)
      raise Fault("the local speech ended")
    except (Fault, OSError) as why:
      self.failed = str(why)
      self.ready.set()
      for take in self.takes:
        if take.final and not take.final.done():
          take.final.set_exception(Fault(self.failed))
      self.takes.clear()
      if self.dictation.listen is self:
        self.dictation.listen = None
      self.dictation.notice(self.failed)

  def said(self, said: dict[str, object]) -> None:
    recording = self.takes[-1] if self.takes and self.takes[-1] is self.dictation.take else None
    match said:
      case {"ready": True}:
        self.ready.set()
      case {"loading": "download"}:
        done = said.get("done") or 0
        if isinstance(done, int) and done // 10 != self.shown:
          self.shown = done // 10
          self.dictation.notice(f"downloads the model of the local speech, once: {done}%")
      case {"loading": _}:
        self.dictation.notice("prepares the model of the local speech, which takes minutes the first time")
      case {"level": int(level)} if recording:
        recording.levels.append(level / 100)
        self.dictation.say({"effect": "level", "level": level})
      case {"text": str(text), "final": True} if self.takes:
        take = self.takes.pop(0)
        if take.final and not take.final.done():
          take.final.set_result(text)
      case {"text": str(text)} if recording:
        recording.draft, recording.since = text, time.monotonic()
        self.dictation.spoken(text, False)
      case {"error": str(error)} if self.takes:
        take = self.takes.pop(0)
        if take.final and not take.final.done():
          take.final.set_exception(Fault(error))
      case {"error": str(error)}:
        self.dictation.notice(error)

  def line(self, word: str) -> None:
    if self.child and self.child.stdin and self.child.returncode is None:
      self.child.stdin.write(f"{word}\n".encode())

  def start(self, take: Take) -> None:
    take.local, take.task = self, self.task
    take.final = asyncio.get_running_loop().create_future()
    self.takes.append(take)
    self.line("start")

  def stop(self) -> None:
    self.line("stop")

  def close(self) -> None:
    self.running.cancel()
    if self.child and self.child.returncode is None:
      self.child.kill()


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
  # A server that ends the connection with no answer raises an error of http.client or of the socket.
  except (OSError, http.client.HTTPException, ValueError) as failed:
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


def task(settings: dict[str, object]) -> str:
  """The task of the local speech: Whisper writes English itself, and writes any other language as spoken, which the
  translator then writes in that language."""
  return "translate" if settings.get("language", LANGUAGE) == "English" else "transcribe"


async def about(part: Part) -> About:
  """What the window gives a dictation at once: the keys of the kit."""
  settings = await part.settings()
  # A config of an older kit names the translator by the key `english`, which no default gives.
  renamed = "english" in settings
  if renamed:
    settings["translator"] = settings.pop("english")
  return About(settings, renamed=renamed)


async def words(part: Part, known: "asyncio.Task[About]") -> None:
  """The words of the turns of the open thread, added to what a transcription takes once its life gives them, or none
  when no thread is open. A life at work gives them late, so no draft waits for them."""
  try:
    turned = await part.turns()
  except Refused:
    return
  said = [
    Said(one[0] == "user", one[1])
    for one in turned
    if len(one) > 1 and one[0] in ("user", "assistant") and isinstance(one[1], str)
  ]
  text = "\n\n".join(one.text for one in said)
  # The turns of a long thread take seconds to read, and the microphone never waits for them.
  found = await asyncio.to_thread(terms, "", said, TERMS)
  about = await known
  about.instructions, about.terms, about.before = text, found, text[-1500:]


class Dictation:
  """The dictations of one window, one hold at a time, the last recording of the microphone, which `/voice retry`
  sends again, the local speech when the key final names it, and the effects that they ask of the window, in order."""

  def __init__(self, part: Part) -> None:
    self.part = part
    self.take: Take | None = None
    self.last: Take | None = None
    # The last text that the window left out, since the operator wrote before it came.
    self.left = ""
    self.listen: Listen | None = None
    # Whether the key final named the local speech when the part last read the keys: a change of the key takes the
    # next hold.
    self.local = False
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
        if effect.get("done") and effect.get("text"):
          self.left = str(effect["text"])
          self.notice("you wrote first: /voice retry writes the text")
        else:
          print(f"The window refused {effect['effect']}: {why}", file=sys.stderr)

  def asked(self, take: Take) -> None:
    """What the session gives a take, asked, and what the text of the take waits on, said while none comes."""
    take.about = self.spawn(about(self.part))
    take.words = self.spawn(words(self.part, take.about))
    take.watch = self.spawn(self.watched(take))

  async def watched(self, take: Take) -> None:
    """Says what the text of a take waits on each time that none came for a while, so the operator never looks at a
    window that stands still with no reason."""
    said = ""
    while True:
      await asyncio.sleep(0.25)
      late = bool(take.on) and time.monotonic() - take.since > WAITS
      says = f"{'' if take.released else 'no text yet, '}waiting for {take.on}" if late else ""
      if says and says != said:
        self.say({"effect": "notice", "text": says})
      said = says

  async def prepared(self) -> None:
    """The local speech started with the part when the keys name it, so its model is ready before the first hold."""
    try:
      self.chose(await self.part.settings())
    except Refused:
      pass

  def chose(self, settings: dict[str, object]) -> None:
    self.local = settings.get("final") == LOCAL
    wanted = task(settings)
    if self.listen and (not self.local or self.listen.task != wanted):
      self.listen.close()
      self.listen = None
    if self.local and not self.listen:
      self.listen = Listen(self, wanted)

  def heard(self, event: dict[str, object]) -> None:
    if event.get("node") == VOICE["id"]:
      if event.get("kind") == "submit":
        self.commanded(str(event.get("value") or "").strip())
      return
    match event.get("kind"):
      case "hold":
        self.hold()
      case "release":
        self.release()
      case "cancel":
        self.cancel()
      case "press":
        self.say({"effect": "open", "url": "settings://dictation"})

  def commanded(self, word: str) -> None:
    match word:
      case "":
        self.say({"effect": "open", "url": "settings://dictation"})
      case "terms":
        self.spawn(self.glossary())
      case "retry" if self.take:
        self.notice("a dictation runs: release the bar first")
      case "retry" if self.left:
        self.spoken(self.left, True)
        self.left = ""
      case "retry" if not self.last:
        self.notice("no recording of the microphone to send again")
      case "retry":
        assert self.last
        self.notice("sends the last recording again")
        again = Take(chunks=self.last.chunks, levels=self.last.levels)
        self.asked(again)
        self.spawn(self.finished(again))
      case _:
        self.notice(f"/voice takes terms or retry, not {word}")

  async def glossary(self) -> None:
    known = self.spawn(about(self.part))
    try:
      await words(self.part, known)
      found = (await known).terms
    except Refused as why:
      self.notice(f"the window gave no keys: {why}")
      return
    self.notice("glossary: " + (", ".join(found) or "no terms"))

  def hold(self) -> None:
    if self.take:
      return
    take = self.take = Take()
    self.asked(take)
    if self.local:
      take.on = "the local speech"
      take.drafts = self.spawn(self.listened(take))
      return
    try:
      take.source = microphone(lambda chunk: self.chunk(take, chunk))
    except Exception as failed:
      self.ended(take)
      self.unwatched(take)
      self.spoken("", True)
      self.notice(f"the microphone does not open: {failed}")
      return
    take.drafts = self.spawn(self.drafted(take))

  async def listened(self, take: Take) -> None:
    """A take of the local speech, started once its program is ready, unless the bar was let go before."""
    assert take.about
    try:
      self.chose((await take.about).settings)
    except Refused:
      pass
    if not (listen := self.listen):
      return
    await listen.ready.wait()
    if self.take is take and not listen.failed:
      listen.start(take)

  def chunk(self, take: Take, samples: array) -> None:
    if self.take is not take:
      return
    take.chunks.append(samples)
    take.levels.append(level(samples))
    if take.on == MICROPHONE:
      take.on = VOICE_OF_HIS
    self.say({"effect": "level", "level": min(100, round(math.sqrt(take.levels[-1]) * 200))})

  def ended(self, take: Take) -> None:
    if self.take is take:
      self.take = None
    if take.source:
      take.source.close()
    if take.local:
      take.local.stop()
    if take.drafts:
      take.drafts.cancel()

  def unwatched(self, take: Take) -> None:
    for task in (take.watch, take.words):
      if task:
        task.cancel()

  def cancel(self) -> None:
    if take := self.take:
      self.ended(take)
      self.unwatched(take)

  def release(self) -> None:
    if take := self.take:
      self.ended(take)
      self.left = ""
      if take.chunks:
        self.last = take
      self.spawn(self.finished(take))

  async def finished(self, take: Take) -> None:
    """The final text of a take at the caret, or its draft when none comes, then why: the text of a hold ends each
    notice that the window shows of it. Each release gets its text, also after a fault that no step expects, since the
    window waits for it."""
    take.released, take.since = True, time.monotonic()
    take.on = "the words of the session"
    text, whys = take.draft, []
    try:
      async with asyncio.timeout(FINAL):
        assert take.about and take.words
        known = await take.about
        if known.renamed and not self.warned:
          self.warned = True
          whys.append(RENAMED)
        if (await asyncio.wait({take.words}, timeout=WORDS))[1]:
          whys.append("written with no words of the session, which did not answer")
        take.on = "the local speech" if take.final else OPENROUTER
        if take.final:
          said, english = await self.local_text(take, known), take.task == "translate"
        else:
          said, english = await self.remote_text(take, known), False
        text, take.on = said, OPENROUTER
        try:
          text = said if english else await translated(said, known)
        except Fault as why:
          whys.append(f"written as spoken, since {why}")
      if not text:
        whys.append("no words heard")
    except Exception as why:
      reason = {TimeoutError: f"{take.on} gave no answer in {FINAL} s. {RETRY}"}.get(type(why)) or str(why) or repr(why)
      whys.append(f"the draft stays: {reason}" if text and text == take.draft else reason)
    self.unwatched(take)
    self.spoken(text, True)
    for one in whys:
      self.notice(one)

  async def remote_text(self, take: Take, known: About) -> str:
    if max(take.levels, default=0) < SILENCE:
      raise Fault("the microphone heard no sound")
    final = known.settings.get("final")
    if not isinstance(final, str) or not final or final == LOCAL:
      raise Fault("the key final names no model")
    try:
      return await transcribe(final, known, wav(take.chunks))
    except Fault as why:
      raise Fault(f"{why}. {RETRY}") from None

  async def local_text(self, take: Take, known: About) -> str:
    assert take.final
    try:
      said = await asyncio.wait_for(take.final, STOPPED)
    except TimeoutError:
      raise Fault("the local speech gave no final text") from None
    return respell(said.strip(), known.instructions)

  async def drafted(self, take: Take) -> None:
    """Writes the draft, again and again, for as long as the bar is held."""
    assert take.about
    try:
      known = await take.about
    except Refused:
      return
    model = known.settings.get("live")
    if not isinstance(model, str) or not model:
      take.on = "the release of the bar"
      return
    start, seen, kept = 0, 0, ""

    def quiet() -> float:
      ordered = sorted(take.levels)
      return max(SILENCE, ordered[int(len(ordered) * 0.9)] * 0.15) if ordered else SILENCE

    async def words(lo: int, hi: int) -> str:
      # A model makes up words for a part where nobody speaks.
      if not any(one > quiet() for one in take.levels[lo:hi]):
        return ""
      take.on = OPENROUTER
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
        if text:
          take.draft, take.since = text, time.monotonic()
          self.spoken(text, False)
        else:
          take.on = VOICE_OF_HIS
    except Exception as why:
      if self.take is take:
        take.on = ""
        self.notice(f"no draft: {str(why) or repr(why)}")


async def main() -> None:
  part = await Part.attach()
  dictation = Dictation(part)
  part.heard(dictation.heard)
  await part.draw(VIEW)
  dictation.spawn(dictation.prepared())
  await part.closed


if __name__ == "__main__":
  asyncio.run(main())
