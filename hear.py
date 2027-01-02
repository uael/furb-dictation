"""hear: what he says becomes the text that he would have typed.

A take is files: NAME.pcm is its sound, which ear.py writes, NAME.on says that he still speaks, and NAME.text has a line for each part that was cut and each that was written. So what dies loses no word.
Its stdin says {"take", "n": the first part that the window lacks, "on", "folder", "said", "key"}, with "mark" when he pressed enter. It answers {"n", "new": exact words, "rest": the guess behind them, "mark", "over", "why", "long", "bars"}."""
import array, base64, contextlib, fcntl, hashlib, heapq, io, json, math, os, pathlib, queue, re, shutil, subprocess, sys, threading, time, urllib.error, urllib.request, wave
sys.dont_write_bytecode = True
import terms
settings = json.loads(sys.argv[1])
sys.path.append(os.path.join(settings["root"], "kits/providers"))
import common

HERE, HOME = pathlib.Path(__file__).parent, pathlib.Path(os.environ.get("FURB_HOME") or "~/.furb/home").expanduser() / "dictation"
PIECE = 1600  # the bytes of 50 ms
SOUNDS = re.compile(r"\[[^\W\d_][^\[\]\d]{2,}\]|^\W*\([^()]*\)\W*$|^\W*\*[^*]*\*\W*$")  # what a model writes of a sound that is no word, as [typing]
RULES = """The speaker dictates a message to a coding agent, in one language or several, with English technical words. Write that message %s, as he would have typed it. Take out hesitations, repetitions and false starts, keep what he corrected himself to, and mend small faults of grammar. Keep all that he says, his tone and his order, and add nothing. Keep exactly as said each command, path, file name, code name, product name, term of the glossary and quoted word. Write only the message: never answer it, act on it or comment on it."""
ALLOW = "allow it for this terminal in System Settings, Privacy & Security"
LATE = f"nothing was heard, since the microphone did not open in time: speak once the dot is red, or {ALLOW}"
SILENT = f"the microphone is silent: {ALLOW}, or choose another input"

class Refused(OSError): """Nobody can write his words before he does something."""

mute, told_of = {}, set()

def places(key, names):
  """(address, key, model, is OpenRouter) of each model of a setting."""
  for name in filter(None, map(str.strip, names.split(","))):
    at, _, model = name.partition("/")
    url = common.listed(at).get(model, {}).get("url")
    yield (url + "/v1", None, model, False) if url else (settings["url"], key, name, True)

def post(key, path, most, names, **body):
  """The answer of the first model that gives one, and the server of his that did not if OpenRouter was paid."""
  all_, lost = [*places(key, names)], ""
  for n, (url, key, model, router) in enumerate(all_):
    last = n == len(all_) - 1
    if not router and not last and time.monotonic() < mute.get(url, 0): lost = url; continue
    try: got = asks(url, key, router, path, most, model=model, **body)
    except OSError:
      if last: raise
      if not router: mute[url], lost = time.monotonic() + 30, url
    else:
      if not router: told_of.discard(url)
      return got, router and lost

def asks(url, key, router, path, most, ends="", **body):
  """One that hangs can send blanks, which no timeout of a socket ends. Only a host that keeps nothing gets his words."""
  secret = "" if not key else os.environ.get(key["env"], "") if "env" in key else subprocess.run(["cat", os.path.expanduser(key["file"])] if "file" in key else ["sh", "-c", key["run"]] if "run" in key else ["security", "find-generic-password", "-w", "-s", key.get("keychain", "")], capture_output=True, text=True).stdout
  own = ", or turn on kits.dictation.local, by which this Mac hears you" * (sys.platform == "darwin")
  if router and not secret.strip(): raise Refused("no key of OpenRouter stands here: /login openrouter" + own)
  if router: body["provider"] = {"data_collection": "deny"}
  elif ends:
    system, said = body["messages"]
    body.update(reasoning={"effort": "none"}, messages=[system, {**said, "content": f"<dictated>\n{said['content']}\n</dictated>\n\nWrite this message {ends}."}])
  data = json.dumps(body).encode()
  ends, all_ = time.monotonic() + most, b""
  try:
    with common.opened(url + path, data, {"Authorization": "Bearer " + secret.strip()}, most) as got:
      for part in iter(got.read1, b""):
        all_ += part
        if time.monotonic() > ends: raise TimeoutError("no answer came in time")
      told = json.loads(all_)
  except urllib.error.HTTPError as why:
    with contextlib.suppress(ValueError, KeyError, TypeError): why.msg = json.load(why)["error"]["message"][:200].rstrip(".")
    if not router or why.code not in (401, 402, 403) or "Retry-After" in why.headers: raise
    raise Refused(f"OpenRouter refuses ({why.code}): {why.msg}. {'Add credit at openrouter.ai/settings/credits' if why.code == 402 else '/login openrouter'}{own}") from why
  with (HOME / "paid.jsonl").open("a") as file: file.write(json.dumps({"at": time.time(), "model": body["model"], "usd": (told.get("usage") or {}).get("cost")}) + "\n")
  return told

def plain(why): return str(getattr(why, "reason", why))[:100]
def held(why):
  with contextlib.suppress(ValueError): return float((getattr(why, "headers", None) or {}).get("Retry-After", 0))
  return 5

def swings(piece):
  """How alike a sound is to itself a moment later, from 67 to 400 Hz. A throat comes over 0.8, keys and a room do not."""
  low = [sum(piece[at:at + 4]) / 4 for at in range(0, len(piece) - 3, 4)]
  low, best = [one - sum(low) / len(low) for one in low], 0
  for far in range(10, 60):
    one, two = low[:-far], low[far:]
    both = math.sqrt(sum(a * a for a in one) * sum(b * b for b in two))
    best = max(best, sum(a * b for a, b in zip(one, two)) / both) if both else best
  return best

class Local:
  """The speech and the translation of this Mac, by listen/ beside this file."""
  FOLDER = pathlib.Path.home() / ".cache/furb-dictation"
  def __init__(self): self.lock, self.child, self.rest = threading.Lock(), None, None
  def source(self): return hashlib.sha256(b"".join(one.read_bytes() for one in sorted((HERE / "listen").rglob("*")) if one.is_file())).hexdigest()
  def stands(self): return (made := self.FOLDER / "made").exists() and made.read_text() == self.source()
  def begins(self, tell):
    """Build it once for all windows, and wait until the model is ready: macOS fits that to this Mac in minutes, the first time."""
    if os.uname().sysname + os.uname().machine != "Darwinarm64": raise OSError("kits.dictation.local runs on a Mac with Apple silicon alone")
    self.FOLDER.mkdir(parents=True, exist_ok=True)
    with (self.FOLDER / "lock").open("w") as one:
      tell("another window makes the speech of this Mac ready")
      fcntl.flock(one, fcntl.LOCK_EX)
      if not self.stands():
        tell("builds the speech of this Mac, once")
        shutil.copytree(HERE / "listen", self.FOLDER / "listen", dirs_exist_ok=True)
        got = subprocess.run(["nice", "swift", "build", "-c", "release", "--package-path", self.FOLDER / "listen"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if got.returncode: raise OSError("the speech of this Mac does not build. It needs `xcode-select --install`: " + next((row for row in got.stdout.splitlines() if "error:" in row), got.stdout[-200:]))
      self.child = subprocess.Popen([self.FOLDER / "listen/.build/release/listen", self.FOLDER / "models"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
      while "ready" not in (line := self.line()): tell(line["waits"])
      (self.FOLDER / "made").write_text(self.source())
  def line(self):
    line = json.loads(self.child.stdout.readline() or '{"fault": "the speech of this Mac ended"}')
    if "fault" in line: raise OSError(line["fault"])
    return line
  def ask(self, tell, **words):
    with self.lock:
      if self.rest: self.rest.cancel()
      if not self.child or self.child.poll() is not None: self.begins(tell)
      print(json.dumps(words), file=self.child.stdin, flush=True)
      try: return self.line()["text"]
      finally:
        self.rest = threading.Timer(600, self.child.terminate)
        self.rest.daemon = True
        self.rest.start()

class Ear:
  def __init__(self): self.child = subprocess.Popen([sys.executable, "-B", HERE / "ear.py"], stdin=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
  def hears(self, sound):
    if self.child.poll() is not None: self.__init__()
    print(sound, file=self.child.stdin, flush=True)
  def fault(self): return self.child.stderr.read().strip()[-200:] if (self.child.poll() or 0) > 0 else ""

FAR = settings.get("far")  # the window records, where he sits

class Take:
  why, line, ear, alone = "", None, None, settings["local"]
  asked = seen = came = begun = on = mark = guessing = over = lacks = mute = since = open = 0  # came: when sound came last, or he let go. open: the recorder there has no end yet
  gone = ""
  sure = 0, 0, ""  # of the open part, by its number: up to where a guess stands for good, and its words
  def __init__(self, line):
    self.name, self.told, self.parts, self.guesses, self.levels, self.loud, self.how = line["take"], line["n"], [], {}, [], [], line
    self.sound, self.on_, self.text = (HOME / f"{self.name}.{end}" for end in ("pcm", "on", "text"))
    for one in (self.sound, self.text): one.touch()
    for row in map(json.loads, self.text.open()):
      if "part" in row: self.parts[row["part"]]["text"], self.odd = row["text"], row.get("why", "")
      else: self.parts.append(row)
  def starts(self, f, *x): threading.Thread(target=f, args=x, daemon=True).start()
  def keep(self, row):
    with self.text.open("a") as file: file.write(json.dumps(row) + "\n")

  def gets(self, line):
    if line.get("sound"):  # with a take it is all of it
      with self.sound.open("wb" if "take" in line else "ab") as file: file.write(b"".join(map(base64.b64decode, line["sound"])))
    if "take" in line and "sound" in line: self.open, self.came = 1, time.monotonic()
    if "silent" in line: self.open, self.gone, self.why = 0, line["silent"], line["silent"] or self.why
  def follows(self, line):
    self.gets(line)
    if self.on and not line["on"]: self.came = time.monotonic()
    if line["on"] and not self.on: self.since = self.sound.stat().st_size // PIECE
    self.how, self.on, self.over = line, line["on"], False
    self.mark = self.mark or line.get("mark", False)
    self.on_.touch() if self.on else self.on_.unlink(True)
  def silent(self):
    if FAR: return not self.open
    with self.sound.open("rb") as file:
      try: fcntl.flock(file, fcntl.LOCK_SH | fcntl.LOCK_NB)
      except OSError: return False
    return True
  def step(self):
    """Read what came, cut a part at a pause, guess the open one, and tell the window what is new."""
    global ear
    silent = self.silent()
    if not silent and not self.on and time.monotonic() - self.came > 3:  # a recorder that waits for macOS holds the sound for ever
      silent, self.open = True, 0
      if self.ear: self.ear.child.kill()
    if self.on:
      self.on_.touch()
      if silent and time.monotonic() - self.asked > 1:
        self.asked = time.monotonic()
        if FAR: self.open = 1; print(json.dumps({"ear": (HERE / "ear.py").read_text(), "take": self.name}), flush=True)
        else:
          if self.ear: self.why = self.ear.fault() or self.why
          ear.hears(self.sound)
          self.ear, ear = ear, Ear()
    with self.sound.open("rb") as file:
      file.seek(len(self.levels) * PIECE)
      while len(piece := file.read(PIECE)) == PIECE:
        if len(self.levels) == self.since: self.why, self.mute = "", 0
        self.levels.append(math.sqrt(sum(one * one for one in array.array("h", piece)) * 2 / PIECE) / 32768)
        self.came = time.monotonic()
        self.loud = heapq.nlargest(40, [*self.loud, self.levels[-1]])
    start, now, ended = self.parts[-1]["to"] if self.parts else 0, len(self.levels), silent and not self.on
    pause = 10 if now - start < 500 else 4  # a part ends at half a second of quiet once it has 6 s, and after 25 s at any short one
    if now > start and (ended or self.mark and self.on): self.cut(start, now)
    elif now - start > 120 and max(self.levels[now - pause:]) < self.quiet(): self.cut(start, now - pause // 2)
    elif now - self.seen >= 20 and settings["live"] and not self.guessing and (self.alone or not self.lacks and time.monotonic() >= self.mute) and self.spoken(self.seen, now):
      _, at, _ = self.sure = self.sure if self.sure[0] == len(self.parts) and self.sure[1] else (len(self.parts), start, "")
      ends = next((k for k in range(now - 4, at + 60, -1) if max(self.levels[k:k + 4]) < self.quiet()), 0)
      self.seen, self.guessing = now, True; self.starts(self.guess, at, ends or now, ends)
    if self.mark and (self.on or ended): self.mark = False; self.cut(now, now, True)
    for self.begun, part in enumerate(self.parts[self.begun:], self.begun + 1):
      if part["text"] is None: self.starts(self.writes, self.begun - 1)
    self.tell(ended)
  def cut(self, start, to, mark=False):
    self.parts.append({"from": start, "to": to, "mark": mark, "text": None if self.spoken(start, to) else ""})
    self.keep(self.parts[-1])
  def quiet(self):
    """The level under which nobody speaks here. The 40 loudest pieces tell how loud he is."""
    return max(0.002, self.loud[min(math.ceil(len(self.levels) / 10), len(self.loud)) - 1] * 0.15)
  def spoken(self, start, to): return sum(one > self.quiet() for one in self.levels[start:to]) > 1
  def tell(self, ended):
    new, mark = [], False
    while self.told < len(self.parts) and self.parts[self.told]["text"] is not None and not mark:
      new, mark, self.told = [*new, self.parts[self.told]["text"]], self.parts[self.told]["mark"], self.told + 1
    self.over = ended and self.told == len(self.parts)
    heard = self.levels[self.since:]
    none = self.over and not any(heard)
    if none: self.why = SILENT if heard else self.ear and self.ear.fault() or self.why or LATE
    deaf = self.on and len(heard) > 12 and not any(heard[-12:])
    line = {"take": self.name, "n": self.told, "new": " ".join(filter(None, new)), "rest": "" if mark else " ".join(filter(None, (n < len(self.parts) and self.parts[n]["text"] or self.guesses.get(n) for n in range(self.told, len(self.parts) + 1)))), "mark": mark, "over": self.over, "none": none, "lacks": self.lacks, "shut": bool(self.on and not heard and (self.gone if FAR else self.ear and self.ear.child.poll())),
      "why": SILENT if deaf else self.why or self.odd * self.over, "long": len(self.levels) // 20, "bars": "".join("▁▂▃▄▅▆▇█"[min(int(one * 60), 7)] for one in heard[-8:]) if self.on else ""}
    if line != self.line: self.line = line; print(json.dumps(line), flush=True)

  def hears(self, model, start, to, most=math.inf):
    if not self.spoken(start, to): return ""
    with self.sound.open("rb") as file: file.seek(start * PIECE); pcm = file.read((to - start) * PIECE)
    known = self.names() if any(swings(array.array("h", pcm[at * PIECE:(at + 1) * PIECE])) > 0.8 for at in range(to - start) if self.levels[start + at] > self.quiet()) else []
    respelled = lambda text: self.spells(" ".join(SOUNDS.sub(" ", text or "").split()))
    if self.alone: return respelled(local.ask(self.waits, sound=base64.b64encode(pcm).decode(), **{"terms": known} if known and model == settings["hearing"] else {}))
    with wave.open(made := io.BytesIO(), "wb") as file: file.setparams((1, 2, 16000, 0, "NONE", "")); file.writeframes(pcm)
    body = {"input_audio": {"data": base64.b64encode(made.getvalue()).decode(), "format": "wav"}}
    if known: body.update(keyterms=known, prompt="\n".join([*(text for _, text in self.how["said"]), self.before(start)])[-1500:].strip())  # with no voice in it a model writes these as his words
    sends = lambda **more: self.posts("/audio/transcriptions", min(most, (5 if model == settings["hearing"] else 3) + (to - start) / 200), model, **{**body, **more})
    try: got = sends()
    except urllib.error.HTTPError as why:
      if why.code != 400 or not known: raise
      got = sends(keyterms=[one for one in known if len(one) <= 30][:100])
    return respelled(got.get("text"))
  def posts(self, path, most, names, **body):
    got, lost = post(self.how["key"], path, most, names, **body)
    if lost and lost not in told_of:
      told_of.add(lost)
      self.odd = f"{lost.split('/')[2].split(':')[0]} does not answer: OpenRouter writes this take, which costs"
    return got
  def spells(self, text): return terms.respell(text, self.how["folder"], settings["words"], self.names())
  def names(self): return terms.terms(self.how["said"], self.how["folder"], settings["words"])
  def before(self, start): return " ".join(part["text"] or "" for part in self.parts if part["to"] <= start)
  odd = ""
  def translates(self, said, start, most):
    language = settings["language"]
    if self.alone and said and language: return local.ask(self.waits, text=said, to=language)
    if self.alone or not said or not settings["translator"]: return said
    how = f"in {language}: translate what is in another language, and keep what is in {language}" if language else "in the language that he speaks"
    rules = RULES % how
    rules += f" Glossary: {', '.join(self.names())}." + f" It goes on behind these words, which you do not write again: {self.before(start)[-600:]}" * bool(self.before(start))
    got = self.posts("/chat/completions", most, settings["translator"], ends=how, temperature=0, max_tokens=200 + len(said), reasoning={"effort": "minimal", "exclude": True}, messages=[{"role": "system", "content": rules}, {"role": "user", "content": said}])
    text = (got["choices"][0]["message"]["content"] or "").strip()
    return text if 0 < len(text) < 2 * len(said) + 80 else said
  def guess(self, at, to, ends):
    n, _, said = self.sure
    try:
      self.guesses[n] = said = f"{said} {self.hears(settings['live'], at, to)}".strip()
      if ends: self.sure = n, to, said
      if not self.alone and not self.lacks: self.why = ""
    except Exception as why: self.fails(why); self.mute = math.inf if isinstance(why, Refused) else time.monotonic() + held(why)
    self.guessing = False
  def waits(self, why): self.why = f"your words are kept: {why}"
  def fails(self, why):
    code = getattr(why, "code", 0)
    if not self.alone and not code and local.stands(): self.alone, self.odd = True, f"{why}: this Mac wrote it" * bool(why.__cause__)
    self.why = str(why) if isinstance(why, Refused) and not self.alone else plain(why) + f" ({code})" * bool(code) + ": your words are kept, and it tries again"
  def left(self, began): return math.inf if self.on else max(began, self.came) + 8 - time.monotonic()
  def writes(self, n):
    """The exact words of a part. A model that fails gives its place to that of the live words."""
    part, said, code, began = self.parts[n], None, 0, time.monotonic()
    for turn in range(1 << 30):
      if self.lacks: return
      try:
        if said is None: said = self.hears(turn % 2 and settings["live"] or settings["hearing"], part["from"], part["to"], self.left(began) + 3)
        try: text = self.translates(said, part["from"], max(1, min(4, self.left(began) + 3)))
        except Exception as why:
          if isinstance(why, Refused) and local.stands() and not self.alone or 0 < held(why) <= self.left(began): raise
          text, self.odd = said, f"{plain(why)}: your words stand as you spoke them"
        text = self.spells(text)
        self.keep({"part": n, "text": text, "why": self.odd})
        part["text"], self.why, self.mute = text, self.odd, 0
        return
      except Exception as why:
        was, code = code, getattr(why, "code", 0)
        if was == code == 400: said, self.odd = "", "no model takes the sound of a part: say it again"
        self.fails(why)
        rest = max(min(2 ** turn / 2, 15), held(why))
        self.lacks = not self.alone and (isinstance(why, Refused) or rest > self.left(began))
        if self.lacks: self.why = self.why.replace(": your words are kept, and it tries again", ", and OpenRouter writes nothing")
        for left in range(0 if self.lacks else int(rest * 5), 0, -1):
          if left / 5 > self.left(began): break
          time.sleep(0.2)

local = Local()

def main():
  global ear
  HOME.mkdir(parents=True, exist_ok=True)
  for old in HOME.glob("[0-9]*"):
    if time.time() - old.stat().st_mtime > 7 * 86400: old.unlink()
  ear, take, lines = None if FAR else Ear(), None, queue.Queue()
  threading.Thread(target=lambda: [lines.put(json.loads(line)) for line in sys.stdin] + [lines.put(None)], daemon=True).start()
  while True:
    try: line = lines.get(timeout=0.05 if take and not take.over else None)
    except queue.Empty: line = {}
    if line is None: return
    if line and "take" not in line:
      if take and take.name == line.get("of", take.name): take.gets(line)
      line = {}
    if line and not (take and take.name == line["take"]):
      for one in [take.on_, *[take.sound, take.text] * (take.how["on"] == "bar")] if take else []: one.unlink(True)
      take = Take(line) if line["take"] else None
    if line and take: take.follows(line)
    if take: take.step()

if __name__ == "__main__": main()
