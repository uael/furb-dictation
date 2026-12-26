"""terms: the names that a speech model cannot guess, for its glossary, and the right spelling of what it wrote. They come from the words that the person taught, from the glossaries of his rules and skills, from the talk, and from the files of the project."""
import functools, glob, os, re, subprocess

ENDS = ("s", ""), ("es", ""), ("ies", "y"), ("ed", ""), ("ed", "e"), ("ing", ""), ("ing", "e"), ("er", ""), ("er", "e"), ("est", ""), ("ier", "y"), ("ly", "")
GLOSSARY = re.compile(r"\*\*([^*\n<>{}\[\]]{2,40})\*\*(?: \(spoken: ([^)]*)\))?:")
NOISE = re.compile(r"```[\s\S]*?```|(?:https?://|[~.]?/)\S+|\b\w+['’]t\b")  # nobody says a path, a link or a block of code
WORD = re.compile(r"(?<![\w$@./-])[^\W\d_][\w.-]*[^\W_]")
COINED = re.compile(r"[a-z]+(?:-[a-z]+)*")
HEARD = ["daemon: demon, démon", "daemons: demons, démons", "worktree: work tree, work free, word tree", "rebase: rebas, rebass", "pull request: pool request, poule request, poule requête",
  "pull requests: pool requests, poules requests, poules requestes, poules requêtes, pull requestes, pull requestles"]  # what each model writes for a word of this craft
PLACES = "~/.agents/AGENTS.md", "~/.agents/skills/*/SKILL.md", "AGENTS.md", "CLAUDE.md", ".agents/skills/*/SKILL.md", ".claude/skills/*/SKILL.md"

@functools.lru_cache(None)
def dictionary():
  try: return frozenset(open("/usr/share/dict/words", encoding="utf-8", errors="replace").read().lower().split("\n"))
  except OSError: return frozenset()
def english(word):
  """Whether English has the word or a form of it. With no dictionary only the form of a word tells a name."""
  twice = re.fullmatch(r"(.*(.))\2(?:ed|ing|er|est)", word)  # stopped, bigger
  return not dictionary() or not dictionary().isdisjoint([word, *[word[:-len(end)] + put for end, put in ENDS if word.endswith(end)], *(twice.groups()[:1] if twice else [])])
def named(word, before):
  """A capital inside of it, a short acronym that is no word, or a capital in the middle of a sentence."""
  return bool(re.search(r"[a-z][A-Z]", word) or word.isalpha() and word.isupper() and len(word) < 9 and (len(word) < 4 or not english(word.lower())) or word[0].isupper() and re.fullmatch(r"[a-z,] ", before))

@functools.lru_cache(None)
def glossary(folder):
  """Each term of a glossary that holds here, with what is heard in its place."""
  found = {}
  for path in [path for place in PLACES for path in glob.glob(os.path.join(folder, os.path.expanduser(place)))]:
    with open(path, encoding="utf-8", errors="replace") as file: part = file.read().partition("\n## Glossary\n")[2]
    found.update({term: forms.split(",") for term, forms in GLOSSARY.findall(part)})
  return found
@functools.lru_cache(None)
def files(folder):
  """The names in this folder that nobody finds in a dictionary."""
  got = subprocess.run(["git", "-C", folder, "ls-files"], capture_output=True, text=True, errors="replace").stdout.splitlines()[:20000]
  names = {part.split(".")[0] for path in got for part in path.split("/")[-2:]}
  return sorted((one for one in names if 3 < len(one) < 30 and COINED.fullmatch(one) and not all(map(english, one.split("-")))), key=len)[:60]
def taught(words): return {term.strip(): forms.split(",") for term, _, forms in (one.partition(":") for one in words)}

def terms(said, folder, words):
  """The most useful first. said holds [whether a person said it, text]."""
  score = {**dict.fromkeys(files(folder), 1), **{term: 2 if all(map(english, term.lower().split())) else 10 for term in glossary(folder)}, **dict.fromkeys(taught(words), 1 << 20)}
  for person, text in said:
    prose = NOISE.sub(" ", text)
    for match in WORD.finditer(prose):
      word = match[0]
      if len(word) > 40 or sum(map(str.isdigit, word)) > 4 or re.search(r"[._-]{2}", word): continue
      # a person who speaks another language says words that no English dictionary has
      if named(word, prose[max(0, match.start() - 2):match.start()]) or not person and COINED.fullmatch(word) and not all(map(english, word.split("-"))): score[word] = score.get(word, 0) + 3
  return sorted(score, key=lambda term: -score[term])[:300]

def respell(text, folder, words, known):
  """What the person taught always holds. Of a glossary only a form that is one word and no English one is safe: another can be what he meant. A known name gets its own capitals."""
  pairs = {form.strip(): term for those in (taught(words), taught(HEARD)) for term, forms in those.items() for form in forms}
  pairs = {**{one: term for term, forms in glossary(folder).items() for one in map(str.strip, forms) if len(one) > 3 and one.isalpha() and not english(one.lower())}, **pairs}
  pairs.update({term: term for term in reversed(known) if len(term) > 2 and " " not in term and not english(term.lower())})
  for form in sorted(filter(None, pairs), key=len, reverse=True):
    text = re.sub(r"(?<![\w-])%s(?![\w-])" % re.escape(form).replace(r"\ ", r"[\s-]+"), lambda _: pairs[form], text, flags=re.I)
  return text
