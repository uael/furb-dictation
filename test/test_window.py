"""The window part of the kit, run as a window runs it: a fake window speaks the frames of a view to it on its stdin and
its stdout, a fake OpenRouter answers on a local port, and a WAV file plays as the microphone."""

import asyncio
import json
import math
import os
import re
import shutil
import threading
import time
import wave
import pytest
from array import array
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

KIT = Path(__file__).parent.parent
KEY = "the key of the test"
TURNS = [
  ["user", "Use **kubectl** (spoken: cubectl): the command line of Kubernetes. Deploy it with FurbLand.", None, None],
  ["assistant", "await bash('kubectl get pods')", None, None],
]
SETTINGS = {"final": "exact/final", "live": "fast/live", "translator": "fast/translator"}


class OpenRouter(ThreadingHTTPServer):
  """A fake OpenRouter: each speech model writes its own text, and the language model writes the text that it gets
  after the first two letters of the language that its prompt names, as `EN:`. It keeps each request, and whether it
  carried the key."""

  def __init__(self) -> None:
    self.asked: list[tuple[str, dict, bool]] = []
    # How many requests of the final text fail before one passes.
    self.failing = 0
    # How long each draft takes, and whether each connection ends with no answer.
    self.slow = 0.0
    self.drops = False
    super().__init__(("127.0.0.1", 0), Handler)
    threading.Thread(target=self.serve_forever, daemon=True).start()

  @property
  def api(self) -> str:
    return f"http://127.0.0.1:{self.server_address[1]}"


class Handler(BaseHTTPRequestHandler):
  server: OpenRouter

  def do_POST(self) -> None:
    body = json.loads(self.rfile.read(int(self.headers["content-length"])))
    self.server.asked.append((self.path, body, self.headers["authorization"] == f"Bearer {KEY}"))
    if self.server.drops:
      self.close_connection = True
      return
    if body["model"] == "fast/live":
      time.sleep(self.server.slow)
    if self.path == "/audio/transcriptions" and body["model"] == "exact/final" and self.server.failing:
      self.server.failing -= 1
      data = json.dumps({"error": {"message": "the provider is down"}}).encode()
      self.send_response(502)
      self.send_header("content-type", "application/json")
      self.send_header("content-length", str(len(data)))
      self.end_headers()
      self.wfile.write(data)
      return
    if self.path == "/audio/transcriptions":
      said = {"fast/live": "ouvre le", "exact/final": "ouvre le cubectl"}[body["model"]]
      answer = {"text": said}
    else:
      language = re.search(r"Write that message in (\w+)", body["messages"][0]["content"])
      code = language[1][:2].upper() if language else "??"
      answer = {"choices": [{"message": {"content": f"{code}: " + body["messages"][1]["content"]}}]}
    data = json.dumps(answer).encode()
    self.send_response(200)
    self.send_header("content-type", "application/json")
    self.send_header("content-length", str(len(data)))
    self.end_headers()
    self.wfile.write(data)

  def log_message(self, *_: object) -> None:
    pass


def tone(path: Path, seconds: float, loud: float) -> Path:
  with wave.open(str(path), "wb") as out:
    out.setnchannels(1)
    out.setsampwidth(2)
    out.setframerate(16000)
    samples = array("h", (round(loud * 32767 * math.sin(2 * math.pi * 440 * at / 16000)) for at in range(int(16000 * seconds))))
    out.writeframes(samples.tobytes())
  return path


class Window:
  """The fake window: it mounts the view of the part, answers each request, and keeps each effect."""

  def __init__(self, child: asyncio.subprocess.Process, settings: dict[str, object]) -> None:
    self.child = child
    self.settings = settings
    self.effects: list[dict] = []
    self.trees: list[dict] = []
    # Whether the life of the open thread answers no ask of its turns, and whether the window leaves out a final text.
    self.mute = False
    self.leaves = False
    self.reader = asyncio.create_task(self.read())

  async def say(self, frame: dict) -> None:
    assert self.child.stdin
    self.child.stdin.write((json.dumps(frame) + "\n").encode())
    await self.child.stdin.drain()

  async def read(self) -> None:
    assert self.child.stdout
    while line := await self.child.stdout.readline():
      asked = json.loads(line)
      match asked["verb"]:
        case "view.tree":
          self.trees.append(asked["tree"])
          answer = {"answer": "done"}
        case "view.effect":
          self.effects.append(asked["effect"])
          answer = {"answer": "done"}
          if self.leaves and asked["effect"].get("done"):
            error = {"error": "refused", "why": "The operator wrote first."}
            await self.say({"frame": "refused", "id": asked["id"], "why": "The operator wrote first.", "error": error})
            continue
        case "config":
          data = [{"key": ["dictation", key], "value": value, "skill": "dictation"} for key, value in self.settings.items()]
          answer = {"answer": "values", "data": data}
        case "turns" if self.mute:
          continue
        case "turns":
          answer = {"answer": "values", "data": TURNS}
      await self.say({"frame": "reply", "id": asked["id"], "answer": answer})

  async def gesture(self, kind: str, node: str = "bar", value: str | None = None) -> None:
    await self.say({"frame": "view.event", "viewer": "v1", "node": node, "kind": kind, "value": value})

  async def until(self, found, seconds: float = 20) -> None:
    async def waited() -> None:
      while not found():
        await asyncio.sleep(0.05)

    await asyncio.wait_for(waited(), seconds)

  def notices(self) -> list[str]:
    return [one["text"] for one in self.effects if one["effect"] == "notice"]

  def spoken(self, done: bool) -> list[str]:
    return [one["text"] for one in self.effects if one["effect"] == "spoken" and one["done"] == done]


def client(folder: Path) -> Path:
  """The client of furb as a window gives it to a part: the folder that holds `furb/skill.py` and `furb/protocol.py`
  alone. `FURB_SDK` names a folder that holds them, such as the `src` of a checkout of furb."""
  sdk = Path(os.environ["FURB_SDK"]).expanduser() / "furb"
  (folder / "furb").mkdir(parents=True, exist_ok=True)
  for name in ("skill.py", "protocol.py"):
    shutil.copy(sdk / name, folder / "furb" / name)
  return folder


async def opened(
  api: str, microphone: Path, settings: dict[str, object] = SETTINGS, outside: dict[str, str] | None = None
) -> Window:
  uv = shutil.which("uv")
  assert uv
  environment = {
    **os.environ,
    "PYTHONPATH": str(client(microphone.parent / "client")),
    "FURB_DICTATION_API": api,
    "FURB_DICTATION_MICROPHONE": str(microphone),
    "OPENROUTER_API_KEY": KEY,
    **(outside or {}),
  }
  child = await asyncio.create_subprocess_exec(
    uv, "run", "--quiet", "--script", str(KIT / "window.py"),
    stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, env=environment,
  )
  window = Window(child, settings)
  await window.say({"frame": "view.mount", "viewer": "v1", "life": "", "slot": {"slot": "footer"}, "skill": "dictation"})
  await window.until(lambda: window.trees, 60)
  return window


def run(test) -> None:
  asyncio.run(test())


def test_a_hold_writes_drafts_and_its_release_writes_the_final_text_in_english_with_the_terms_of_the_thread(
  tmp_path: Path,
) -> None:
  server = OpenRouter()

  async def test() -> None:
    window = await opened(server.api, tone(tmp_path / "said.wav", 2, 0.3))
    bar = {"id": "bar", "node": "hold", "label": "Dictate", "inert": False}
    assert [one["children"][0] for one in window.trees] == [bar]
    assert window.trees[0]["children"][1]["node"] == "command" and window.trees[0]["children"][1]["name"] == "voice"
    await window.gesture("hold")
    await window.until(lambda: window.spoken(False))
    assert window.spoken(False)[0] == "EN: ouvre le"
    assert any(one["effect"] == "level" and one["level"] > 0 for one in window.effects)
    await window.gesture("release")
    await window.until(lambda: window.spoken(True))
    # The glossary of the thread spells right a term that the speech model misheard.
    assert window.spoken(True) == ["EN: ouvre le kubectl"]
    finals = [body for path, body, _ in server.asked if path == "/audio/transcriptions" and body["model"] == "exact/final"]
    assert finals and "kubectl" in finals[0]["keyterms"] and "FurbLand" in finals[0]["keyterms"]
    assert all(body["provider"] == {"data_collection": "deny"} and keyed for _, body, keyed in server.asked)
    window.child.kill()

  run(test)
  server.shutdown()


def test_a_press_of_the_bar_opens_the_settings_of_the_kit(tmp_path: Path) -> None:
  server = OpenRouter()

  async def test() -> None:
    window = await opened(server.api, tone(tmp_path / "said.wav", 2, 0.3))
    await window.gesture("press")
    await window.until(lambda: window.effects)
    assert window.effects == [{"effect": "open", "url": "settings://dictation"}]

  try:
    run(test)
  finally:
    server.shutdown()


@pytest.mark.parametrize(
  ("language", "written"),
  [(None, "EN: ouvre le kubectl"), ("Spanish", "SP: ouvre le kubectl"), ("", "ouvre le kubectl")],
)
def test_the_text_comes_out_in_the_language_of_the_key_language_english_by_default_and_as_spoken_when_it_is_empty(
  tmp_path: Path, language: str | None, written: str
) -> None:
  server = OpenRouter()
  settings = {**SETTINGS, "live": ""} | ({} if language is None else {"language": language})

  async def test() -> None:
    window = await opened(server.api, tone(tmp_path / "said.wav", 2, 0.3), settings)
    await window.gesture("hold")
    await asyncio.sleep(1)
    await window.gesture("release")
    await window.until(lambda: window.spoken(True))
    assert window.spoken(True) == [written]
    chats = [body for path, body, _ in server.asked if path == "/chat/completions"]
    assert [body["model"] for body in chats] == ([] if language == "" else ["fast/translator"])
    window.child.kill()

  try:
    run(test)
  finally:
    server.shutdown()


def test_a_config_that_holds_the_old_key_english_translates_with_it_and_says_once_that_the_key_changed(
  tmp_path: Path,
) -> None:
  server = OpenRouter()
  settings = {"final": "exact/final", "live": "", "translator": "fast/translator", "english": "old/english"}

  async def test() -> None:
    window = await opened(server.api, tone(tmp_path / "said.wav", 6, 0.3), settings)
    for _ in range(2):
      done = len(window.spoken(True))
      await window.gesture("hold")
      await asyncio.sleep(1)
      await window.gesture("release")
      await window.until(lambda: len(window.spoken(True)) > done)
    assert window.spoken(True) == ["EN: ouvre le kubectl"] * 2
    chats = [body["model"] for path, body, _ in server.asked if path == "/chat/completions"]
    assert chats == ["old/english"] * 2
    await window.until(window.notices)
    assert window.notices() == ["Dictation: the key english is now translator, and the key language names the language of the text"]
    window.child.kill()

  try:
    run(test)
  finally:
    server.shutdown()


def test_a_cancel_drops_the_hold_and_writes_nothing(tmp_path: Path) -> None:
  server = OpenRouter()

  async def test() -> None:
    window = await opened(server.api, tone(tmp_path / "said.wav", 2, 0.3))
    await window.gesture("hold")
    await window.until(lambda: window.spoken(False))
    await window.gesture("cancel")
    await asyncio.sleep(1)
    assert window.spoken(True) == []
    assert not any(body["model"] == "exact/final" for _, body, _ in server.asked)
    window.child.kill()

  run(test)
  server.shutdown()


def test_the_command_voice_opens_the_settings_of_the_kit_and_says_the_glossary_of_the_thread(tmp_path: Path) -> None:
  server = OpenRouter()

  async def test() -> None:
    window = await opened(server.api, tone(tmp_path / "said.wav", 2, 0.3))
    await window.gesture("submit", "voice", "")
    await window.until(lambda: window.effects)
    assert window.effects == [{"effect": "open", "url": "settings://dictation"}]
    await window.gesture("submit", "voice", "terms")
    await window.until(lambda: len(window.effects) > 1)
    said = window.effects[1]["text"]
    assert said.startswith("Dictation: glossary: ") and "kubectl" in said and "FurbLand" in said
    assert server.asked == []
    window.child.kill()

  try:
    run(test)
  finally:
    server.shutdown()


def test_a_final_text_that_fails_says_how_to_retry_and_voice_retry_sends_the_same_recording_again(
  tmp_path: Path,
) -> None:
  server = OpenRouter()
  server.failing = 1

  async def test() -> None:
    window = await opened(server.api, tone(tmp_path / "said.wav", 2, 0.3), {**SETTINGS, "live": ""})
    await window.gesture("hold")
    await asyncio.sleep(1)
    await window.gesture("release")
    await window.until(lambda: window.spoken(True))
    assert window.spoken(True) == [""]
    await window.until(window.notices)
    assert window.notices()[-1].endswith("/voice retry sends it again")
    await window.gesture("submit", "voice", "retry")
    await window.until(lambda: len(window.spoken(True)) > 1)
    assert window.spoken(True)[1] == "EN: ouvre le kubectl"
    finals = [body["input_audio"]["data"] for path, body, _ in server.asked if path == "/audio/transcriptions"]
    assert len(finals) == 2 and finals[0] == finals[1]
    window.child.kill()

  try:
    run(test)
  finally:
    server.shutdown()


LISTEN = """#!/bin/sh
echo "$@" > "$(dirname "$0")/args"
echo '{"loading":"download","done":50}'
echo '{"ready":true}'
while read -r line; do
  case $line in
    start) echo '{"level":40}'; echo '{"text":"open the"}' ;;
    stop) echo '{"text":"open the cubectl","final":true}' ;;
  esac
done
"""


@pytest.mark.parametrize(
  ("language", "task", "written", "chats"),
  [(None, "translate", "open the kubectl", []), ("Spanish", "transcribe", "SP: open the kubectl", ["fast/translator"])],
)
def test_the_key_final_at_whisper_dictates_with_the_local_speech_and_asks_openrouter_no_speech(
  tmp_path: Path, language: str | None, task: str, written: str, chats: list[str]
) -> None:
  server = OpenRouter()
  listen = tmp_path / "fake" / "listen"
  listen.parent.mkdir()
  listen.write_text(LISTEN)
  listen.chmod(0o755)
  settings = {**SETTINGS, "final": "whisper"} | ({} if language is None else {"language": language})
  outside = {"FURB_DICTATION_LISTEN": str(listen), "FURB_DICTATION_CACHE": str(tmp_path / "cache")}

  async def test() -> None:
    window = await opened(server.api, tone(tmp_path / "said.wav", 2, 0.3), settings, outside)
    await window.until(lambda: (listen.parent / "args").exists())
    await window.gesture("hold")
    await window.until(lambda: window.spoken(False))
    assert window.spoken(False) == ["open the"]
    assert {"effect": "level", "level": 40} in window.effects
    await window.gesture("release")
    await window.until(lambda: window.spoken(True))
    assert window.spoken(True) == [written]
    assert (listen.parent / "args").read_text().split() == [str(tmp_path / "cache" / "models"), "auto", task]
    assert {"effect": "notice", "text": "Dictation: downloads the model of the local speech, once: 50%"} in window.effects
    assert [path for path, _, _ in server.asked if path == "/audio/transcriptions"] == []
    assert [body["model"] for path, body, _ in server.asked if path == "/chat/completions"] == chats
    window.child.kill()

  try:
    run(test)
  finally:
    server.shutdown()


def test_a_silent_microphone_ends_the_hold_with_no_text_and_says_why(tmp_path: Path) -> None:
  server = OpenRouter()

  async def test() -> None:
    window = await opened(server.api, tone(tmp_path / "silence.wav", 1, 0))
    await window.gesture("hold")
    await asyncio.sleep(0.5)
    await window.gesture("release")
    await window.until(lambda: window.spoken(True))
    assert window.spoken(True) == [""]
    await window.until(window.notices)
    assert window.notices() == ["Dictation: the microphone heard no sound"]
    assert server.asked == []
    window.child.kill()

  run(test)
  server.shutdown()


def test_a_draft_that_does_not_come_says_what_it_waits_on_and_the_text_still_comes(tmp_path: Path) -> None:
  server = OpenRouter()
  server.slow = 6

  async def test() -> None:
    window = await opened(server.api, tone(tmp_path / "said.wav", 8, 0.3))
    await window.gesture("hold")
    await window.until(window.notices)
    assert window.notices() == ["no text yet, waiting for OpenRouter"] and window.spoken(False) == []
    await window.gesture("release")
    await window.until(lambda: window.spoken(True))
    assert window.spoken(True) == ["EN: ouvre le kubectl"]
    window.child.kill()

  try:
    run(test)
  finally:
    server.shutdown()


def test_a_connection_that_ends_with_no_answer_says_so_and_ends_the_hold(tmp_path: Path) -> None:
  server = OpenRouter()
  server.drops = True

  async def test() -> None:
    window = await opened(server.api, tone(tmp_path / "said.wav", 8, 0.3))
    await window.gesture("hold")
    await window.until(window.notices)
    assert window.notices()[0].startswith("Dictation: no draft: fast/live: ")
    await window.gesture("release")
    await window.until(lambda: window.spoken(True))
    assert window.spoken(True) == [""]
    await window.until(lambda: window.notices()[-1].endswith("/voice retry sends it again"))
    window.child.kill()

  try:
    run(test)
  finally:
    server.shutdown()


def test_a_session_that_gives_no_turns_holds_no_draft_and_no_final_text_back(tmp_path: Path) -> None:
  server = OpenRouter()

  async def test() -> None:
    window = await opened(server.api, tone(tmp_path / "said.wav", 8, 0.3))
    window.mute = True
    await window.gesture("hold")
    await window.until(lambda: window.spoken(False))
    await window.gesture("release")
    await window.until(lambda: window.spoken(True))
    assert window.spoken(True) == ["EN: ouvre le cubectl"]
    await window.until(lambda: len(window.notices()) > 1)
    assert window.notices() == [
      "waiting for the words of the session",
      "Dictation: written with no words of the session, which did not answer",
    ]
    window.child.kill()

  try:
    run(test)
  finally:
    server.shutdown()


def test_a_text_that_the_window_leaves_out_says_so_and_voice_retry_writes_it_with_no_other_request(
  tmp_path: Path,
) -> None:
  server = OpenRouter()

  async def test() -> None:
    window = await opened(server.api, tone(tmp_path / "said.wav", 2, 0.3), {**SETTINGS, "live": ""})
    window.leaves = True
    await window.gesture("hold")
    await asyncio.sleep(1)
    await window.gesture("release")
    await window.until(window.notices)
    assert window.notices() == ["Dictation: you wrote first: /voice retry writes the text"]
    window.leaves, asked = False, len(server.asked)
    await window.gesture("submit", "voice", "retry")
    await window.until(lambda: len(window.spoken(True)) > 1)
    assert window.spoken(True) == ["EN: ouvre le kubectl"] * 2 and len(server.asked) == asked
    window.child.kill()

  try:
    run(test)
  finally:
    server.shutdown()
