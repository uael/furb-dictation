"""The glossary that the kit gives a speech model."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from terms import Said, respell, terms


def test_a_term_that_a_glossary_defines_comes_first_then_the_names_of_the_session() -> None:
  said = [Said(True, "Use **kubectl**: the command line. Ask FurbLand and FurbLand about the API of OpenRouter.")]
  got = terms("", said, 10)
  assert got[0] == "kubectl"
  assert got.index("FurbLand") < got.index("OpenRouter")


def test_a_misheard_form_that_a_glossary_gives_is_spelled_right_and_an_english_word_is_not() -> None:
  glossary = "- **kubectl** (spoken: cubectl, cube): the command line of Kubernetes."
  assert respell("run cubectl on the cube", glossary) == "run kubectl on the cube"
