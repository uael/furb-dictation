"""dictation: he holds the space bar and speaks, and his words stand in the input. hear.py beside this window hears and writes them, and here stands only where they go."""
draft = state("draft")
d = state("dictation", take="", on="", n=0, sent=0, lo=0, had="", rest="", sends=0, gone=None, let=0, typed=0, wrote="", fix=None, more=[])  # on: bar (or a space), held or left. sends: when he pressed enter, for words that were still written. let: when he let go. typed: when he wrote here last. wrote: all since his last message. fix: [a word, what was heard, until when furb offers it]. more: [take, n] of each file that waits
h = types.SimpleNamespace(ear=None, key=None, line={}, bars=[], held=me.now + 5, tried=0.0, view="", text="", late="")  # late: words that came too late to go in by themselves. held: when the bar came last. A window that begins while he holds it waits longer for the first one

def key_(): return next((one.get("key") for one in setting("kits.providers.accounts") or [] if one.get("of", one["name"]) == "openrouter"), None) or {"env": "OPENROUTER_API_KEY"}
def follows(**more):
  """Tell hear.py which take this view has now."""
  if not h.ear: h.ear = Program("hear.py", heard, json.dumps(settings)); h.ear.stands = True
  h.key, h.tried, h.text = key_(), me.now, draft.text
  said = [[one.who[:1] == "@", one.text[-2000:]] for one in view.talk.log[-40:] if isinstance(one, Said)]
  h.ear.say(take=d.take, n=d.n, on=d.on, folder=view.talk.state.get("cwd") or me.folder, said=said, key=h.key, **more)
def heard(line):
  if line is None:
    if d.take: notice(f"dictation begins again: {h.ear.why}", "warn"); again(1)
    h.ear, h.late = None, ""
  elif line["take"] == d.take:
    h.line, new, rest = line, line["new"], line["rest"]
    if h.late or not (d.on or d.sends) and d.typed > d.let and me.now - d.let > 3 and len(new + rest) > 1.5 * len(d.rest) * draft.text.startswith(d.rest, d.lo): h.late += joins(h.late, new) + new  # he writes on, and nothing pushes itself in there
    else: puts(new, rest); d.n = line["n"]
    if h.late: return
    if d.sends and (line["mark"] or line["over"]):
      d.sends, d.sent, d.had = 0, d.n, ""
      his(next(does for name, _, does in one("Input").keys() if name == "enter"))
    if d.on == "left" and line["shut"]: return ends()
    if d.take and not d.on: closes(line)

def closes(line):
  """The take ends once all of it is written, or nobody can write it."""
  if line["over"]:
    if line["none"] or line["why"]: notice(line["why"], "warn", 20)
    d.take = ""
    if d.more: dictate("back")
  elif line["lacks"]:
    lays(d.n)
    if "/" in d.gone[0]: d.more[:0] = [d.gone]
    notice(line["why"] + ". What you said is kept, and /dictate back writes it then", "warn", 30)

# Where the words go: exact ones stand for good in front of the guess, which goes with the next line.

def joins(left, right): return " " * bool(left and right and not left[-1].isspace() and right[0] not in " \n.,;:!?")
def puts(new, rest):
  text, caret, lo = draft.text, draft.caret, min(d.lo, len(draft.text))
  end = lo + len(d.rest) * text.startswith(d.rest, lo)  # a guess that he changed is his
  new = joins(text[:lo], new) + new
  rest = joins(text[:lo] + new, rest) + rest
  after = joins(new + rest, text[end:])
  draft.text = text[:lo] + new + rest + after + text[end:]
  if caret >= end: draft.caret, draft.start = caret + len(draft.text) - len(text), None
  elif caret > lo: draft.caret = lo + len(new + rest)
  new, rest = (new, rest + after) if rest else (new + after, "")
  d.lo, d.rest, d.had, d.wrote, h.text = lo + len(new), rest, d.had + new, d.wrote + new, draft.text
def guessed(): return d.rest and draft.text.startswith(d.rest, d.lo)
def lands():
  """Late words go where the caret is, or in place of their guess."""
  if not guessed(): d.lo, d.rest = draft.caret, ""
  puts(h.late, "")
  d.n, h.late = h.line["n"], ""
  closes(h.line)
@on("type", "key", "paste")
def _(*_):
  """They keep their place while he types in front of it."""
  was, h.text = h.text, draft.text
  if was != h.text: d.typed = me.now
  if d.take and was != h.text and (at := len(posixpath.commonprefix([was, h.text]))) < d.lo: d.lo = max(at, d.lo + len(h.text) - len(was))

def takes(name, n): d.take, d.n, d.sent, d.lo, d.had, d.rest, d.sends, d.let = name, n, n, draft.caret, "", "", 0, me.now
def begins(how):
  if me.may == "read": return notice("You can only read here", "warn")
  if h.late: lands()
  d.on, h.held, h.line = how, me.now, {}
  if not d.take: takes(f"{me.now * 1000:.0f}", 0)
  if how != "bar" and not me.notes.get("dictation.used"): send("note", name="dictation.used", value=True)
  follows()
def ends(): d.take, d.on, d.let = d.take * (d.on != "bar"), "", me.now; follows()
def lays(n): d.gone, d.take, d.on, d.sends = [d.take, n], "", "", 0; follows()
def drops():
  """What he said since his last message goes, and stays for /dictate back."""
  puts("", "")
  if h.late: h.late = ""; lays(d.n); return
  if draft.text[:d.lo].endswith(d.had): draft.text, draft.caret = draft.text[:d.lo - len(d.had)] + draft.text[d.lo:], d.lo - len(d.had)
  d.wrote = d.wrote.removesuffix(d.had)
  lays(d.sent)
  notice("dropped. /dictate back brings it back", stay=6)

@on("strikes")
def _(name, said="", *_):
  """The bar comes here before the view that is open. Held as here no hand types it, and a phone repeats nothing."""
  bar, own = name == "type" and not said.strip(" "), holder().name == "Input"
  if d.on == "bar" and not bar: ends()
  if name == "ctrl+space": dictate(); return True
  if d.on == "held":
    if bar: h.held = me.now; return True
    ends()  # the bar went up unseen
  if h.late and own and name == "enter" and guessed(): lands()
  if d.take and own and name == "enter" and not h.late:
    if not d.sends or me.now - d.sends < 1: d.sends = d.sends or me.now; follows(mark=True); return True
    lays(d.n)
    return notice("sent as it stood. /dictate back brings your last words", "warn")
  if d.take and (own or d.on and holder().name != "Tongues") and name == "esc": drops(); return True
  d.sends = 0
  if not bar: h.bars = []; return
  if not h.bars and own and not draft.text: begins("bar") if me.releases and not d.take and "space" not in [name for name, *_ in one("Input").keys()] else h.ear or follows()  # he speaks as he presses
  h.bars += [(h.bars or [0])[-1]] * (len(said) - 1) + [me.now]  # a busy window hears a bar late: it came after the one before, and no more is sure
  if me.now - h.bars[0] >= 0.4 and any(me.now - at < 0.14 * (len(h.bars) - n) for n, at in enumerate(h.bars, 2)):  # more than a hand types
    for _ in h.bars[len(said):]: holder().type("backspace", "")  # those that came before it counted as held
    h.bars = []
    begins("held")
    return True
@on("release")
def _(name, *_):
  h.bars = []
  if d.on in ("bar", "held") and name.endswith("space"): ends()
@on("view")
def _(id, *_):
  if h.view and d.on: ends()
  h.view, h.late = id, ""
  if h.ear or d.take: follows()

@command
def dictate(words: "dictation" = ""):
  """Listen until you press ctrl+space, bring back what you dropped, choose your language, or teach it a word"""
  if not words: return ends() if d.on else lands() if h.late else begins("left")
  if words == "language": return show_view("Tongues")
  if words.endswith(".pcm"):  # said into his phone, whose app laid it here
    d.more += [[words[:-4], 0]]
    if d.take: return
    words = "back"
  if words != "back" and ":" not in words: return notice(f"/dictate doesn't know “{words}”. It takes back, language, or a word to learn, such as kubectl: cubectl", "warn", 12)
  if words != "back": return teaches(*words.partition(":")[::2])
  if d.more: d.gone = d.more.pop(0)
  if not d.gone: return notice("nothing was dropped here", "warn")
  takes(*d.gone)
  d.gone = None
  follows()
completes("dictation")(lambda word: [["back", "the words that you dropped"], ["language", "the language in which your words stand"], ["kubectl:", "and what is heard in its place: from then on kubectl is written there"]])
press("dictate", tip="click to begin or end it")(lambda _: dictate())

AS_SPOKEN, TONGUES = "as you speak", "English French German Spanish Italian Portuguese Dutch Polish Japanese Chinese".split()
class Tongues(Sheet):
  """What he says right now is written in the one that he takes."""
  title, over, hint, behind = "Write your words in", True, "Type to find, or name another language", ""  # behind: the view that was open before
  def rows(self):
    now_ = settings["language"] or AS_SPOKEN
    return [item(one, one, ("current", "accent") if one == now_ else "", [("enter", "write in it" if one != AS_SPOKEN else "write as you speak", lambda one=one: speaks(one))]) for one in dict.fromkeys([*TONGUES, now_, AS_SPOKEN])]
  def found(self):
    other = self.sought.strip().capitalize()
    return super().found() or [item(other, other, "", [("enter", "write in it", lambda: speaks(other))])]
  def ends(self):
    if self.sought: self.sought = ""
    else: keys.on = self.behind
def speaks(language):
  keys.on = one("Tongues").behind
  send("set", name="kits.dictation.language", value="" if language == AS_SPOKEN else language, place="person")
@press("tongue", tip="click to write your words in another language, also those that you say now")
def _(_):
  if keys.on == "Tongues": one("Tongues").ends()
  else: show_view("Tongues", at=settings["language"] or AS_SPOKEN, behind=keys.on or "")

@on("says")
def _(said, *_):
  """He mended a word that he had dictated, so furb offers to write it like that from now on."""
  if said[:1] == "/": return
  parts = lambda text: [word.strip(".,;:!?()\"'“”«»") for word in text.split()[:1000]]
  near = lambda *two: difflib.SequenceMatcher(None, *(one.lower().replace(" ", "") for one in two)).ratio() >= 0.6
  old, new, d.wrote, d.fix = parts(d.wrote), parts(said), "", None
  for does, i, j, k, l in difflib.SequenceMatcher(None, old, new, False).get_opcodes():
    form, term = " ".join(old[i:j]), " ".join(new[k:l])
    if does == "replace" and j - i <= 3 and l - k <= 2 and near(form, term) and (form.lower() != term.lower() or term[1:] != term[1:].lower()): d.fix = [term, form, me.now + 30]
def teaches(term, form=""):
  """Write a word his way from now on, wherever that is heard."""
  term, d.fix, old = term.strip(), None, {one.partition(":")[0].strip(): one for one in settings["words"]}
  forms = [*dict.fromkeys(one.strip() for one in f"{old.get(term, '').partition(':')[2]},{form}".split(",") if one.strip())]
  send("set", name="kits.dictation.words", value=[*{**old, term: ": ".join([term, *[", ".join(forms)] * bool(forms)])}.values()], place="person")
  notice(f"{term} is written so from now on. /config kits.dictation.words has all that you taught", "good", 12)
class Taught(View):
  """The offer stands over his input for half a minute, and takes no key that anything else wants."""
  def stands(self): return bool(d.fix) and me.now < d.fix[2]
  def draw(self):
    again(d.fix[2] - me.now)
    return text(("write ", "dim"), (d.fix[0], "bold"), (" from now on where ", "dim"), (d.fix[1], "bold"), (" is heard?  ", "dim"), (keyed("tab"), ""), (" yes", "dim"), left=edge(), cut=True, on="teach")
@press("teach", tip="click to write it like that from now on")
def _(_): teaches(*d.fix[:2])
@key("tab")
def _():
  """Write the word that you just mended like that from now on"""
  return teaches(*d.fix[:2]) if one("Taught").stands() else False

def tail(said, wide):
  """What fits of its end, where a letter of Chinese takes two columns."""
  said = said[-max(1, wide):]
  while measured([(said, "")]) > max(1, wide): said = said[1:]
  return said
@draws("speaks")
def _(below): return below() or bool(d.take)
@draws("hints")
def _(below): return [*below(), *[("hold space" if me.releases else "ctrl+space", "dictates", "dictate")] * (not draft.text)]
@draws("foot")
def _(below):
  if d.on in ("bar", "held") and me.now - h.held > (5 if me.releases else 0.7): ends()
  if d.take: again(0.5)
  if not d.take or d.on == "bar": return below()
  if (not h.ear or h.key != key_()) and me.now - h.tried > 1: follows()
  line, tongue, drops_ = h.line, settings["language"], text(" ", ("esc", "dim"), (" drops it", "faint"), w=15, on="key esc")
  opens = d.on and not line.get("bars")  # so what he says is lost
  dot, why = ("○", "dim") if opens else ("●", "bad"), line.get("why") or "wait for the red dot: the microphone opens" * bool(opens and me.now - h.tried > 0.4)
  v = holder()
  if v.floats and v.was: v = one(v.was)  # a menu over a list
  said = (d.had + d.rest).replace("\n", " ") * (v.room and not v.writes)  # what stands in the place of the input hides it
  slim = said and me.width < 64  # as a phone over ssh: his words before all else
  if h.late: return row(text("  … ", (tail(h.late, me.width - 2 * max(2, edge()) - 40), "dim"), grow=True, cut=True), text((keyed("ctrl+space"), ""), (" puts it in", "faint"), w=19, on="dictate"), drops_)
  last = lambda used: text((why or tail(said, me.width - 2 * max(2, edge()) - used), "warn" if why else "dim"), grow=True, cut=True)
  bars = 9 * (not said or me.width > 80)  # a list has one row for all, so his words take their place
  waits_ = me.now - (d.let or me.now)
  if not d.on or why: return row(text("  ", *([dot] if d.on else shine("…" if slim else "writing what you said")), (f"  {seconds(int(waits_))}" if waits_ >= 3 and not (d.on or slim) else "", "faint"), "  ", w=5 if d.on or slim else 32), last(21 if slim else 48), drops_)
  end = text(*[("let go", ""), (" to end", "faint")] if d.on == "held" else [(keyed("ctrl+space"), ""), (" ends", "faint")], w=17, on="dictate")
  return row(text("  ", dot, "  {}:{:02}  ".format(*divmod(line.get("long", 0), 60)), (line.get("bars", "").rjust(8, "▁")[:bars], "bad"), w=11 + bars, on="dictate"), *[text((f"in {tongue}" if tongue else "as you speak", "dim"), w=14, on="tongue")] * (me.width > 69), last(67 if bars else 27 if slim else 41), *[end] * bool(bars), drops_)

if d.take or me.notes.get("dictation.used"): follows()
