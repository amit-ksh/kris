# Kris

A desktop assistant for Windows and macOS. Say a task in Hindi, English or both, and it does it on your computer while you watch.

Built with Sarvam AI for the Sarvam Year-End Hackathon, track: Stop Procrastinating.

## Start (Windows)

1. Install Python 3.11 or newer.
2. Run `setup.bat` once, then `run.bat`.
3. Choose how to sign in: your Sarvam key, `SARVAM_API_KEY` from `.env`, your own agent, or the demo.

To build `dist\Kris\Kris.exe`, run `build.bat`.

On macOS use `./setup.sh` and `./run.sh` (`./build.sh` makes `dist/Kris.app`), then allow Accessibility, Screen Recording and Microphone. **The macOS version has not been tested.**

## Use

| Key | Does |
|---|---|
| Tap Ctrl+Alt+K | Show or hide Kris. The window you were in is the one it works with |
| Hold Ctrl+Alt+K | Speak, then release to run it. While a task runs, this speaks a correction |
| Ctrl+Alt+. | Stop the running task |
| Tap Ctrl+Alt+K while working | Hold the task and type a correction |
| Ctrl+Enter | Approve. Esc declines |
| Ctrl+H, Ctrl+, | History, Settings |

Try: “Downloads folder ki files ko type ke hisaab se folders mein rakho”.

## What it does

- Reads the window you are in, then clicks, types and presses keys.
- **Show me** mode points at what to click while you do it; **Preview** shows the plan before anything happens.
- Simple commands such as "open calculator" or "calculator kholo" run at once, without using the model.
- Double-clicks and right-clicks, and asks before opening a file or replacing a filled spreadsheet cell.
- Remembers your last task, so "now do the same for this one" works.
- Works while you do: it presses and fills without your mouse or keyboard, with Auto, Watch and Background modes.
- Shows itself as a peacock-feather pointer that moves differently when it reads, types, clicks, waits or needs you.
- Answers in the language you use (English, Hindi, Hinglish and more); the app itself is in English.
- Lists, moves and deletes files inside your everyday folders. Deletes go to the Recycle Bin; moves can be undone.
- Voice in and spoken replies through Sarvam.
- Select text in any app and tap the shortcut: translate (11 languages), explain or summarise it, then copy, hear or replace it.
- Takes corrections while it works, keeps a history of what it did, and notifies you if you hid it.
- Asks before anything risky; refuses passwords, banking and command shells.
- Sarvam by default with daily limits you can change, or connect any OpenAI-compatible agent.

## Privacy

To do a task, Kris sends the text of the window you are working with, file names it lists, and sometimes a screenshot of that window to your AI provider. Voice goes to Sarvam. Selected text is read on your computer when you use the shortcut, and sent only when you pick an action or a task refers to it. Do not use it on a window holding something you would not send to them.

## Develop

```
.venv\Scripts\python -m unittest discover -s tests -t .   # offline tests
.venv\Scripts\python -m tests.live_e2e     # real API, practice window and folder; uses credit
.venv\Scripts\python -m tests.live_apps    # Calculator, Edge, voice, sign-in, own agent; uses credit
.venv\Scripts\python -m tests.live_ui      # remaining app features; scripted model, no credit
.venv\Scripts\python -m tests.offscreen_ui  # interface with no windows shown
.venv\Scripts\python -m tests.live_packaged  # clicks through the demo in dist\Kris\Kris.exe
```

| Path | What it is |
|---|---|
| `app/` | The application |
| `tests/` | Offline tests and the live end-to-end test |
| `design/` | Vrindavan design system and landing page |
| `docs/` | Architecture (text and visual) |

See `docs/ARCHITECTURE.md` for safety rules and known limits.
