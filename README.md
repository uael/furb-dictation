# furb-dictation

Dictation for the window of [furb](https://github.com/uael/furb). Hold the space bar and speak. A draft of your words
shows above the input about twice a second. When you release the bar, the final text goes in at the caret.

You can speak any language, with English technical words. The text comes out in English, or in the language that you
choose, or as you said it, and each command, path, name and term stays as you said it.

## Install

You need [uv](https://docs.astral.sh/uv/) and a key of [OpenRouter](https://openrouter.ai).

1. Clone this repository.
2. Turn the kit on in `.furb/config.json` of a project, or in `.furb/config.local.json` for your machine alone:

   ```json
   { "skills": { "dictation": "path/to/furb-dictation" } }
   ```

3. Set `OPENROUTER_API_KEY` in the environment of furb.

The first hold installs the audio library of the kit, so it can take some seconds.

## Use

- Hold the space bar in the window and speak.
- Release the bar to write the final text at the caret.
- Push Escape while you hold the bar to drop the dictation.
- Click the bar to open the settings of the kit.

The kit reads the turns of the open thread. Each name, tool and term of those turns goes to the speech models as a
glossary, so they spell your words right. A skill can also give a term and how people say it, as
`**kubectl** (spoken: cubectl): the command line of Kubernetes`. The kit then writes `kubectl` each time it hears
`cubectl`.

## Settings

Set the keys under `dictation` in a config of furb:

| Key | Default | What it does |
| --- | --- | --- |
| `final` | `elevenlabs/scribe-v2` | The speech model that writes the final text at the release. |
| `live` | `microsoft/mai-transcribe-2.5` | The speech model that writes the draft. An empty text turns the draft off. |
| `language` | `English` | The language of the text, as `Spanish`. An empty text keeps the text as you said it. |
| `translator` | `google/gemini-3.5-flash-lite` | The model that writes the text in that language. An empty text keeps the text as you said it. |

The key `translator` was named `english` before: a config that still holds `english` keeps working, and the first
dictation says that the key changed.

## What leaves your machine

The audio of each hold goes to OpenRouter, with the glossary and the end of the open thread. Each request asks for
providers that keep no data. Nothing else leaves the machine, and the kit keeps no audio on the disk.

## Cost

OpenRouter bills each request at the price of its model. One hold sends one request for the final text, one for each
draft and one for each translation. Turn `live` off to send fewer requests.

## Test

```sh
FURB_SDK=path/to/furb/src uv run --with pytest --with miniaudio pytest test
```

`FURB_SDK` names the folder that holds `furb/skill.py` and `furb/protocol.py`, such as the `src` folder of a checkout
of furb. The tests use a fake window, a fake OpenRouter and a WAV file as the microphone, so they need no key and no
network.
