# Dictation, a kit of [furb](https://github.com/uael/furb2)

Hold the space bar and speak. Your words stand in the input as you say them, in the language that you choose, with the names of your work spelled right. `ctrl+space` or `/dictate` leaves it on, `enter` sends what you said, `esc` drops it, and `/dictate back` brings it back.

A press on the language in the foot chooses another one, also for what you say right now. When you mend a word before you send it, `tab` has furb write it like that from then on, and `/dictate kubectl: cubectl` teaches such a word by hand.

To begin, type `/install uael/furb-dictation`. It asks the models of OpenRouter, so sign in there once by `/login openrouter`. With `kits.dictation.local` on, a Mac with Apple silicon hears you by itself, with no key and no network: the first time it builds its program and gets a model of 632 MB, and from then on it steps in whenever no key or no network is there. macOS asks once whether your terminal may hear you. On Linux it takes `parec`, `pw-record` or `arecord`.

The sound stays in `$FURB_HOME/dictation` for a week, and what each request cost in `paid.jsonl` there.
