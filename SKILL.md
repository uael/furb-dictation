---
name: dictation
description: Writes what the operator says into the input of the window while he holds the space bar.
metadata:
  furb-window: window.py
  furb-config: keys.json
---
Hold the space bar in the window and speak: a fast speech model of OpenRouter writes a draft above the input about
twice a second, and when you release the bar, the most exact one writes the final text at the caret. Escape while you
hold drops the dictation, and a click on the bar opens its keys. Both models take the words of the open thread as a glossary: names, tools and jargon of its
turns, and each term that a glossary of a skill defines, as `**kubectl** (spoken: cubectl): ...`. A fast language
model then writes the text in the language of the key `language`, English by default, and keeps each command, path, name and term as you said it.

The window part reads the key of OpenRouter from `OPENROUTER_API_KEY`, and its keys from the configs, under
`dictation`: `final`, `live` and `translator`, each a model of OpenRouter, and `language`, the language of the text.
An empty `live` turns the draft off, and an empty `language` or `translator` keeps the text as spoken. A config that
still names the translator `english` keeps working, and the first dictation says that the key changed.
