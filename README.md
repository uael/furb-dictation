# Dictation

Hold the space bar and speak your message. You can also type /dictate, and you choose the language. It needs an OpenRouter account, or a Mac with Apple silicon.

<img src="window.webp" width="760" alt="The words of somebody who speaks appear in the input: Let each voucher end after a hundred uses and say so in the cart.">

It's a kit for [furb](https://github.com/uael/furb). In a session, type:

```
/install dictation
```

Sign in once with `/login openrouter`, because models at [OpenRouter](https://openrouter.ai) turn the sound into words, and it bills you by use. Then hold the space bar, speak, let go, and press `enter` to send.

| To | Do |
| --- | --- |
| speak without holding a key, or where the terminal can't tell that you let it go | press `ctrl+space`, and again when you are done |
| drop what you said | press `esc` |
| get it back | type `/dictate back` |
| write in another language | click the language below the input |
| teach it a word | type `/dictate kubectl: cubectl`, with the right word first, then what it heard |

It looks up names in your project and in the conversation, so most of them are spelled right. If you mended a word before sending, press `tab` right after it, and the word is learned.

## Without an account

On a Mac with Apple silicon and macOS 14 or newer, open `/config` and turn on `On this Mac only`. Then nothing leaves your Mac. It needs `xcode-select --install`, and it downloads a model of 632 MB the first time. Translating needs macOS 26.

## Limits

- What you say is written in English, whatever you speak, until you choose another language.
- macOS asks once whether your terminal may use the microphone. Linux needs `parec`, `pw-record` or `arecord`.
- OpenRouter gets the sound, the end of the conversation and names from your project.
- A model that another computer of yours lends, as `windows-pc/NAME` in `/config`, costs nothing. List OpenRouter behind it, after a comma, for the times when that computer is off.
- The sound stays on your machine for 7 days, in `~/.furb/home/dictation`.
