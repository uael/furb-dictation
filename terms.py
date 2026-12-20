"""The words of a session that a speech model would not guess, such as the names of projects, tools and people, for
its glossary. Nothing to maintain: they come from the turns of the open thread, with the glossaries of its skills."""

import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path

DICTIONARY = Path("/usr/share/dict/words")
ENDS = (
  ("s", ""), ("es", ""), ("ies", "y"), ("ed", ""), ("ed", "e"), ("ing", ""), ("ing", "e"), ("er", ""), ("er", "e"),
  ("est", ""), ("est", "e"), ("ier", "y"), ("iest", "y"), ("ly", ""),
)
DEFINED = re.compile(r"\*\*([^*\n<>{}\[\]\\]{2,40})\*\*(?: \((?:spoken|private)[^)]*\))?:")
NOISE = re.compile(r"```[\s\S]*?```|\(spoken:[^)]*\)|&\w+;|\b\w+['’]t\b")
PATHS = re.compile(r"(?:https?://|[~.]?/)\S+")
WORD = re.compile(r"(?<![\w$@./-])[^\W\d_][\w.-]*[^\W_]")
COINED = re.compile(r"[a-z]+(?:-[a-z]+)*")
SPOKEN = re.compile(r"\*\*([^*\n]+)\*\* \(spoken: ([^)]*)\)")


@dataclass(frozen=True)
class Said:
  """A text of the session. What the user said is not English when he speaks French, so only the form of a word
  counts there."""

  user: bool
  text: str


@cache
def dictionary() -> frozenset[str]:
  try:
    return frozenset(DICTIONARY.read_text(encoding="utf-8", errors="replace").lower().split("\n"))
  except OSError:
    return frozenset()


def english(word: str) -> bool:
  """Whether English has the word, as it is or as a simple form of another. With no dictionary, only the form of a
  word tells a name."""
  known = dictionary()
  if not known:
    return True
  stems = [word, *(word[: -len(end)] + put for end, put in ENDS if word.endswith(end))]
  if doubled := re.fullmatch(r"(.*(.))\2(?:ed|ing|er|est)", word):
    stems.append(doubled[1])
  return any(stem in known for stem in stems)


def named(word: str, before: str) -> bool:
  """Whether the form of a word tells a name: a capital inside it, a short acronym that is no English word, or a
  capital after a word of a sentence."""
  inner = any(one.islower() and two.isupper() for one, two in zip(word, word[1:]))
  acronym = 2 <= len(word) <= 8 and word.isalpha() and word.isupper() and (len(word) < 4 or not english(word.lower()))
  proper = word[0].isupper() and len(before) == 2 and before[1] == " " and (before[0].islower() or before[0] == ",")
  return inner or acronym or proper


def terms(system: str, said: list[Said], limit: int) -> list[str]:
  """The terms, the most useful first: those that a glossary defines, then the most frequent ones."""
  score: dict[str, int] = {}

  def add(term: str, by: int) -> None:
    score[term] = score.get(term, 0) + by

  for text in [system, *(one.text for one in said)]:
    for term in DEFINED.findall(text):
      if len(term.split(" ")) <= 4:
        add(term, 1000)

  def read(text: str, user: bool, by: int) -> None:
    # Paths, links and long blocks of code hold names that nobody says, and what a glossary gives as spoken is how a
    # term is misheard.
    prose = PATHS.sub(" ", NOISE.sub(" ", text))
    for match in WORD.finditer(prose):
      word = match[0]
      if len(word) > 40 or sum(one.isdigit() for one in word) > 4 or re.search(r"[._-]{2}", word):
        continue
      coined = not user and COINED.fullmatch(word) and not all(english(one) for one in word.split("-"))
      if named(word, prose[max(0, match.start() - 2) : match.start()]) or coined:
        add(word, by)

  read(system, False, 1)
  for one in said:
    read(one.text, one.user, 3)
  return [term for term, _ in sorted(score.items(), key=lambda one: -one[1])[:limit]]


def respell(text: str, glossaries: str) -> str:
  """The text with each term that a glossary says is misheard, such as `**term** (spoken: turm)`, in its right
  spelling. Only a form that is one word, no English word and no name that the text also uses is safe to replace:
  another can be what the user meant."""
  used = re.sub(r"\(spoken:[^)]*\)", "", glossaries).lower()
  for term, forms in SPOKEN.findall(glossaries):
    for form in (one.strip() for one in forms.split(",")):
      if len(form) >= 4 and form.isalpha() and not re.search(r"\s", term) and not english(form.lower()):
        if form.lower() not in used:
          pattern = rf"(?<![\w-]){re.escape(form)}(?![\w-])"
          text = re.sub(pattern, lambda _: term, text, flags=re.IGNORECASE)
  return text
