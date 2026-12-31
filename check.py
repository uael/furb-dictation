"""The stories of dictation on the real furb: he holds the bar in a real window, a stand-in for the microphone plays tones, and one for the paid models writes a word for each tone.

PYTHONPATH=<furb>/check uv run -q --no-project -p 3.14 --with pyte python -B check.py [NAME .. or long]     `long` plays the longer ones."""
import array, base64, contextlib, http.server, itertools, json, math, pathlib, sys, threading, time
import play

FRENCH, ENGLISH = "un deux trois quatre cinq six sept huit neuf cubectl".split(), "one two three four five six seven eight nine cubectl".split()
PLAYED = """
class Mac:
  was = at = 0
  def begin(self, file):
    self.file, self.mouth = file, os.environ["MOUTH"]
    while os.path.exists(self.mouth + ".shut"): time.sleep(0.1)  # macOS asks whether this terminal may hear him
  def hears(self):
    if (now := os.stat(self.mouth).st_mtime) != self.was:
      self.was, self.sound, since = now, open(self.mouth, "rb").read(), self.mouth + str(now)
      if not os.path.exists(since): open(since, "w").close()
      self.at = int((time.time() - os.stat(since).st_mtime) * 20) * 1600  # a mouth speaks on while nobody hears it
    self.file.write((self.sound[self.at:self.at + 1600] + b"\\3\\0\\xfd\\xff" * 400)[:1600])
    self.at += 1600
    time.sleep(0.02)
    return True
  def end(self): pass
Linux = Mac
"""
SWIFT = """#!/usr/bin/env python3
import json, os, shutil, sys, urllib.request
if "build" in sys.argv:
  os.makedirs(at := sys.argv[-1] + "/.build/release")
  sys.exit(not shutil.copy(__file__, at + "/listen"))
print(json.dumps({"waits": "gets the speech model"}), json.dumps({"ready": True}), sep="\\n", flush=True)
for line in sys.stdin: print(urllib.request.urlopen("URL/mac", line.encode()).read().decode(), flush=True)
"""

def tones(said):
  """0.25 s for each word, with its place in FRENCH in the last bits of each sample, and a second of quiet for a dot."""
  sound = array.array("h")
  for word in said.split():
    if word != ".": sound.extend(int(9000 * math.sin(math.pi * n / 40)) // 16 * 16 + FRENCH.index(word) for n in range(4000))
    sound.extend([3, -3] * (8000 if word == "." else 800))
  return sound.tobytes()
def written(sound):
  pcm = array.array("h", sound)
  runs = [[*those] for loud, those in itertools.groupby((pcm[at:at + 400] for at in range(0, len(pcm), 400)), lambda piece: max(piece) > 4000) if loud]
  return " ".join(FRENCH[run[0][0] % 16] for run in runs if len(run) > 7)
def turned(text, was=FRENCH, to=ENGLISH): return " ".join(to[was.index(one)] if one in was else one for one in text.split())

class Models(http.server.BaseHTTPRequestHandler):
  def do_POST(self):
    asked, on = json.loads(self.rfile.read(int(self.headers["Content-Length"]))), self.server
    if on.off: return self.connection.close()
    on.asked.append(self.path)
    if on.code and self.path != "/mac":
      self.send_response(on.code)
      if on.holds: self.send_header("Retry-After", str(on.holds))
      self.end_headers()
      return self.wfile.write(b'{"error": {"message": "Insufficient credits."}}')
    if "sound" in asked: got = {"text": written(base64.b64decode(asked["sound"]))}
    elif "text" in asked: got = {"fault": "it takes macOS 26"} if getattr(on, "lacks", 0) else {"text": turned(asked["text"])}
    elif "messages" in asked:
      how, text = (one["content"] for one in asked["messages"])
      got = {"choices": [{"message": {"content": turned(text) if "in English" in how else text}}]}
    else:
      if asked["model"] == "exact": time.sleep(on.slow)
      got = {"text": " ".join(written(base64.b64decode(asked["input_audio"]["data"])[44:]).split()[:1 if asked["model"] == "live" and getattr(on, "short", 0) else None]).replace("neuf", "zorbex" if "zorbex" in asked.get("keyterms", []) else "sorbet")}
    body = json.dumps({**got, "usage": {"cost": 0.1}}).encode()
    with contextlib.suppress(OSError):
      self.send_response(200)
      self.end_headers()
      self.wfile.write(body)
  def log_message(self, *_): pass

class Desk(play.World):
  """Its steps beside those of play.py: `says/8 WORDS` so many times into the microphone, `down` and `up` for the bar, `models NAME VALUE` and `py` for what else he does or has to be so."""
  def __init__(self, *how):
    super().__init__(*how)
    self.models = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Models)
    self.models.slow, self.models.off, self.models.code, self.models.holds, self.models.asked, self.bar, url = 0.3, False, 0, 0, [], threading.Event(), f"http://127.0.0.1:{self.models.server_port}"
    threading.Thread(target=self.models.serve_forever, daemon=True).start()
    before, main = (ear := self.home / "kits/dictation/ear.py").read_text().split("\nif __name__")
    ear.write_text(f"{before}{PLAYED}\nif __name__{main}")
    with (self.home / "furb.toml").open("a") as toml: toml.write(f'hearing = "exact"\nlive = "live"\nwords = ["kubectl: cubectl"]\nurl = "{url}"\n')
    self.env |= {"OPENROUTER_API_KEY": "none", "MOUTH": str(self.at / "mouth")}
    (self.folder / "zorbex.py").touch()
    (swift := self.at / "swift").write_text(SWIFT.replace("URL", url))
    swift.chmod(0o755)
  def end(self):
    self.bar.set()
    super().end()
    self.models.shutdown()
  def repeats(self, up, wait=0.3):
    """The bar is down: it repeats after 0.3 s, and a busy window hears two at once."""
    while True:
      with contextlib.suppress(OSError): self.face.put(" " * (1 + (wait < 0.3)))
      if up.wait(wait): return
      wait = 0.05
  def signs(self, text, wait, up=False):
    """One after the other as from a phone, or with each release as from a Mac."""
    for sign in text: self.face.put(sign); time.sleep(wait); up and self.face.put(f"\x1b[{ord(sign)};1:3u")
  def late(self, *signs):
    """The same to a busy window."""
    tell = self.face.process.send_signal
    tell(play.signal.SIGSTOP); self.signs(*signs); tell(play.signal.SIGCONT)
  def step(self, line):
    verb, _, rest = line.partition(" ")
    verb, _, times = verb.partition("/")
    several = {
      "opens": ["holds git add zorbex.py", "another", "type \x1b[?3u", "see hold space dictates"],
      "another": ["open 120x40", "see ⌃space dictates"],
      "tap": ["type \x00"],
      "takes": [f"says/8 {rest} .", "down", f"see/20 {turned(rest)}"],
      "sends": [f"model say('{rest}')", "key enter", f"see/20 {rest}"]}
    if verb in several: return [*map(self.step, several[verb])]
    match verb:
      case "says":
        (new := self.at / "mouth.new").write_bytes(tones(f"{rest} " * int(times or 1)))
        new.rename(self.at / "mouth")
      case "down":
        self.bar = threading.Event()
        threading.Thread(target=self.repeats, args=(self.bar,), daemon=True).start()
      case "speaks":  # 0.3 s after he presses the bar, whether anybody hears him or not
        (mouth := self.at / "mouth").write_bytes(b"\3\0\xfd\xff" * 2400 + tones(rest))
        (self.at / f"mouth{mouth.stat().st_mtime}").touch()
        self.step("down")
      case "up": self.bar.set(); time.sleep(0.05); self.face.put("\x1b[32;1:3u"); self.step("says")
      case "models": name, value = rest.split(); setattr(self.models, name, json.loads(value))
      case "py":
        if (got := eval(rest, {**globals(), "w": self})) is not None and not got: raise play.Red(f"it is not so: {rest}")
      case _: super().step(line)

LAWS = {
  "words": ("""dictation window 6 | He dictates with the words of his trade written right, at the first hold of the key after each restart, or leaves it on with a sign that it listens
opens
says un deux trois . quatre cinq . six cubectl neuf un deux trois quatre . cinq six
down
see/8 one two three
see let go to end
see/20 kubectl zorbex one two three four five six
up
see enter send
sends Heard.
read one two three four five six kubectl zorbex one two three four five six
holds pkill -f $FURB_HOME/.*/ear.py
send /dictate
see ⌃space ends
says sept . huit
see/8 seven eight
sends Again.
read seven eight
see ⌃space ends
says sept neuf
see/8 seven zorbex
tap
see enter send
sends More.
speaks quatre cinq huit .
see/20 four five eight""", ("update(keyterms=known, ", "update(")),
  "views": ("""dictation window 9 | It works while another view is open, names its language in the foot, and goes on through a kill and a newer furb
opens
send /help
see Send, or answer
says un deux trois quatre . cinq six sept huit un deux . neuf
down
see/8 in English
see/20 one two
press in English
see/8 Portuguese
press as you speak
see/8 Send, or answer
see/8 as you speak
see/20 zorbex
models slow 60
says trois quatre cinq six sept huit trois
see/20 cinq six sept huit trois
holds/20 tail -1 ../h/dictation/*.text | grep null
says trois un cinq . sept un deux un
kill window
kill daemon
models slow 0.3
wait 2
open 120x40
see/20 as you speak
type \x1b[?3u
see/20 un deux un
up
gone/8 esc drops it
key esc
see enter send
py "un deux trois quatre cinq six sept huit un deux zorbex trois quatre cinq six sept huit trois trois un cinq sept un deux un" in turned(w.face.text().replace("▕", ""), ENGLISH, FRENCH)""", ("< 10", "< 0.3")),
  "space": ("""dictation window 9 | While he types a space is only a space, and in a question only a tick, also where a busy window hears it late, and enter while his last words are still written sends them once they stand
opens
py [w.signs(" a b  c", 0.03, True), w.signs(" d ", 0.15), w.late(" ", 0.13), time.sleep(0.02), w.signs("  e ", 0.15), w.late("   ", 0.2)]
see a b c d e
wait 1
holds ! ls ../h/dictation/*.pcm
models slow 5
takes un deux trois
up
model say('Heard.')
key enter
see writing what you said
see/20 Heard.
py "a b  c d    e one two three" in json.dumps(w.asks())
model await choose("Which?", {"Ants": [60, "a"], "Bees": [55, "b"]}, many=True)
holds rm ../mouth1*
send Go
see Bees
says un
py w.signs(" ", 0.5, True) or not [*w.at.glob("mouth1*")]""", ("enumerate(h.bars, 2)", "enumerate(h.bars, 1)")),
  "waits": ("""dictation window 9 | A question that comes while he speaks waits in one row, also before his first word stands there, and what he says stays his message
opens
model await bash("until test -e go; do sleep 0.1; done"); await choose("Which?", {"Ants": [60, "a"], "Bees": [55, "b"]})
send Go
says .
down
see/20 let go to end
holds touch go
see/30 asks you
gone/1 Bees
says/8 un deux trois .
see/20 one two three
up
key enter
see/20 Bees
see one two three one""", ("or bool(d.take)", "")),
  "page": ("""dictation window 9 | In the page of /remote neither a held bar nor /dictate opens the microphone of the machine far away: he reads where to press
py w.env.update(OPENS="http://127.0.0.1:1")
opens
down
wait 2
up
see/9 press 🎤
holds ! find ../h/dictation -size +0 | grep pcm
send /dictate
wait 2
see hold space dictates""", ('"OPENS" in os.environ', "False")),
  "alone": ("""dictation window 9 | With no key and no network this Mac writes his words, once he turned that on, and from then on by itself. Where it cannot translate they stand as he spoke them, and he reads why
py w.env.pop("OPENROUTER_API_KEY")
models lacks 1
opens
says un deux trois
down
see/9 no key of OpenRouter
up
see What you said is kept
gone/9 esc drops it
set kits.dictation.local true
window 1
says/8 un deux trois .
down
see/20 un deux trois
see/20 as you spoke them
up
gone/20 esc drops it
models lacks 0
set kits.dictation.local false
window 1
takes quatre cinq six
up
py {*w.models.asked} == {"/mac"}""", ("and local.stands()", "and False")),
  "unpaid": ("""dictation window 9 | OpenRouter refuses for good, as with no credit: he reads it while he speaks, the take ends with what to do, nothing asks again, and /dictate back writes his words later. Where this Mac can hear him it writes them and says why. What OpenRouter holds back for a moment comes by itself
opens
models code 402
says/8 un deux trois .
down
see/20 OpenRouter refuses (402)
up
see/9 Add credit at
gone esc drops it
py w.models.asked.clear()
wait 4
py not w.models.asked
models code 401
send /dictate back
see/9 (401)
models holds 2
models code 402
send /dictate back
see/9 your words are kept
models code 0
see/20 one two three
gone/20 esc drops it
key ctrl+u
set kits.dictation.local true
window 1
says/8 quatre cinq .
down
see/20 four five
up
gone/20 esc drops it
set kits.dictation.local false
window 1
models holds 0
models code 403
key ctrl+u
says/8 six sept .
down
see/20 six seven
up
see/20 this Mac wrote it""", ('or "Retry-After" in why.headers: raise', "or True: raise")),
  "late": ("""dictation window 9 | Words that come late, while he types on, wait beside the input: one key puts them at the caret, another drops them, and enter sends without them. Those that come at once stand there by themselves
opens
says un deux trois .
down
see/9 un deux
up
type  mine
see/9 one two three mine
gone/9 esc drops it
key ctrl+u
set kits.dictation.live ""
window 1
models slow 7
says quatre cinq .
down
see let go to end
wait 2
up
type typed
wait 4
type  on
see/20 four five   ⌃space puts it in
see typed on
sends Heard.
read typed on
see four five   ⌃space puts it in
type so  far
key left left left left
tap
see so four five far
gone puts it in
says six sept .
down
wait 2
up
wait 4
type ther
see/20 six seven   ⌃space puts it in
kill window
open 120x40
see/20 six seven   ⌃space puts it in
key esc
gone puts it in
gone six seven
key ctrl+k ctrl+u
send /dictate back
see/20 six seven
open 60x40
says . . un .
tap
see/9 0:01
py any("●" in row and "esc drops it" in row and {*"▁▂▃▄▅▆▇█"} & {*row} for row in w.face.text().splitlines())""", ("me.now - d.let > 3 and", "False and")),
  "guess": ("""dictation window 9 | Where a guess stands as its words come late, enter sends all of them in its place
opens
models slow 7
models short true
says un deux trois quatre .
down
see/9 un
wait 3
up
type  mine
see/20 one two three four   ⌃space puts it in
see un mine
sends Heard.
read one two three four mine""", ("and guessed(): lands()", "and 0: lands()")),
  "tongue": ("""dictation window 9 | A press on the language in the foot opens a list of them, and what he says right now stands in the one that he takes
opens
says/6 un deux . trois . quatre
tap
see/20 one two
press in English
see Portuguese
see current
key esc
gone Portuguese
see ⌃space ends
press in English
see Portuguese
type fre
gone Portuguese
key enter
see/9 in French
see/20 trois quatre
holds grep French ../h/furb.toml
key esc
gone esc drops it
send /dictate language
see Portuguese
send swedish
gone Portuguese
holds grep Swedish ../h/furb.toml""", ('d.on and holder().name != "Tongues"', "d.on")),
  "mends": ("""dictation window 9 | He mends a word that he dictated, and one key has furb write it like that from then on. /dictate takes such a word too
opens
set kits.dictation.words []
window 1
says un deux cubectl
tap
see/20 one two cubectl
tap
gone/20 esc drops it
key ctrl+w
type kubectl
see one two kubectl
sends Heard.
see write kubectl from now on where cubectl is heard
key tab
see/9 kubectl is written so
gone is heard?
says trois cubectl
tap
see/20 three kubectl
tap
gone/20 esc drops it
sends Again.
gone is heard?
send /dictate threeish: three
see/9 threeish is written so
holds grep 'threeish: three' ../h/furb.toml
says trois quatre
tap
see/20 threeish four""", (">= 0.6", ">= 2")),
  "shut": ("""dictation window 9 | All that he says from the red dot on stands there. A microphone that does not open, or not in time, says so and ends the take by itself, in the middle of a draft
opens
type before after
key left left left left left left
holds touch ../mouth.shut
down
see/3 wait for the red dot
holds rm ../mouth.shut
gone/9 wait for the red dot
models slow 9
says un deux trois .
see/20 before un deux trois after
up
holds touch ../mouth.shut
down
see/3 wait for the red dot
up
see/20 the microphone did not open
gone/3 esc drops it
see/20 before one two three after""", ("- self.came > 3", "- self.came > 99")),
  "turn": ("""dictation long 9 | A terminal that tells no release, as that of a phone: a space is a space however long he waits after it, one press of ctrl+space starts, the next one ends, and what he types on stands after his words
another
py w.signs("a  b   c ", 0.35)
see a b c
wait 4
holds ! ls ../h/dictation/*.pcm
says/8 un deux trois .
tap
see/20 one two three
see ⌃space ends
tap
gone/20 esc drops it
type  and more
see and more""", ('name == "ctrl+space"', 'name == "ctrl+q"')),
  "offline": ("""dictation long 9 | With no network the foot says that his words are kept. They stream on once it is back, with no pause of his
opens
models off true
says/60 un deux
down
see/20 your words are kept
models off false
see/9 un deux un deux
models off true
up
wait 2
models off false
see/40 one two
gone/40 esc drops it""", ("if self.lacks: return", "if turn: return")),
  "noise": ("""dictation long 9 | He holds the bar and says nothing, in a room that is not quite still: nothing is asked, and what stood in the input stands there. A microphone that gives only silence is told while he speaks
opens
type before
says/20 .
down
see/9 let go to end
wait 5
up
gone/20 esc drops it
see before
py (w.at / "mouth").write_bytes(bytes(1600000))
down
see/20 the microphone gives only silence
py not w.models.asked""", ("in self.levels[start:to]) > 1", "in self.levels[start:to]) > -1")),
  "drops": ("""dictation long 9 | esc drops what he says, and /dictate back brings it back. Where the release of the bar is lost, his next sign ends the take. What he says into his phone comes as files. Each request that he pays is one line with its price
opens
takes un deux trois
up
key esc
see /dictate back brings it back
gone one two three
send /dictate back
see/20 one two three
gone/20 esc drops it
py [(w.folder / f"{n}.pcm").write_bytes(tones(said)) for n, said in enumerate(("quatre cinq", "six sept"))]
holds (sleep 3; for n in 0 1; do echo "[\\"click\\", \\"orders /dictate $PWD/$n.pcm\\"]"; done; sleep 9) | furb page | grep 'four five six seven'
py (rows := [json.loads(row) for row in (w.home / "dictation/paid.jsonl").open()]) and len(rows) == len(w.models.asked) and {row["model"] for row in rows} >= {"exact", "live"} and {row["usd"] for row in rows} == {0.1}
key ctrl+u
takes sept huit un
see let go to end
py w.bar.set()
type x
gone/1 let go to end
see/20 seven eight one""", ("lays(d.sent)", "d.take = d.on = ''")),
  "rests": ("""dictation long 9 | Where nobody ever dictated no program stands beside the window. The first bar brings it, and from then on it stands ready. One that dies while he speaks begins again, and the words come
opens
wait 2
holds ! pgrep -f $FURB_HOME/.*hear.py
py w.face.put(" ")
holds/9 pgrep -f $FURB_HOME/.*hear.py
key backspace
says/8 un deux trois .
down
see/20 un deux trois
holds pkill -9 -f $FURB_HOME/.*hear.py
see/30 one two three one two three one two three
up
kill window
open 120x40
holds/9 pgrep -f $FURB_HOME/.*hear.py""", ('d.take or me.notes.get("dictation.used")', "True")),
}
LAWS |= {name: (LAWS[of][0], fault) for name, of, *fault in (
  ("slim", "late", "(me.width > 69)", "1"), ("asks", "unpaid", "if self.lacks: return", "pass"), ("streams", "offline", "not self.mute", "not self.why"), ("steps", "unpaid", '" * bool(why.__cause__)', '" * 0'), ("first", "words", "me.releases and not d.take", "False"), ("ended", "words", "self.__init__()", "return"), ("typed", "space", 'take.how["on"] == "bar"', "False"), ("ticks", "space", '"space" not in', '"" not in'), ("left", "page", 'd.on == "left"', "False"),
  ("brought", "drops", "if d.take: return", "pass"), ("pays", "drops", 'get("cost")', 'get("price")'),
  ("mute", "noise", "deaf = self.on and", "deaf = False and"), ("phone", "turn", "0.14 *", "9 *"),
  ("untold", "alone", "        return said", "        raise"), ("lost", "drops", "ends()  # the bar went up unseen", "pass  #"), ("again", "shut", "self.levels[self.since:]", "self.levels"), ("opens", "shut", 'not line.get("bars")', "False"), ("ready", "rests", "own and not draft.text", "False"), ("crash", "rests", 'h.ear, h.late = None, ""', 'h.late = ""'))}
LAWS["begun"] = LAWS["views"][0].replace("window", "long", 1), ("else: self.parts.append(row)", "else: self.parts.append(row); self.begun += 1")

if __name__ == "__main__":
  play.World, long = Desk, sys.argv[1:] == ["long"] and bool(sys.argv.pop())
  play.prove(str(pathlib.Path(__file__).resolve().parent), {name: law for name, law in LAWS.items() if sys.argv[1:] or long == (" long " in law[0][:16])})
