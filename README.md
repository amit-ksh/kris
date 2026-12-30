# Kris

### [Visit the website: amit-ksh.github.io/kris](https://amit-ksh.github.io/kris/)

See what Kris does, watch the demo and download it there.

An assistant for Windows, with early previews for macOS and Android. Say a task in your own language, and it does it on your computer or phone while you watch.

Built with Sarvam AI for the Sarvam Year-End Hackathon, track: Stop Procrastinating.

[![Watch the Kris film on YouTube](design/demo-poster.jpg)](https://youtu.be/Qfo3YfRvG-o)

**[Watch the 5-minute film on YouTube](https://youtu.be/Qfo3YfRvG-o)**: ten Indian languages, three tasks at once, your PC run from your phone, and Kris on Android. With English subtitles.

## Download

**Windows 10 and 11:** get [`Kris-setup.exe`](https://github.com/amit-ksh/kris/releases/latest/download/Kris-setup.exe) and run it. No Python and no administrator rights needed.
**The program is not code-signed**, so Windows may show a "Windows protected your PC" warning: choose More info, then Run anyway, only if you got it from the [Releases page](https://github.com/amit-ksh/kris/releases).
Uninstall it from Windows Settings, Apps. That keeps your settings and history in `%APPDATA%\Kris`; sign out in Kris first to remove your saved key.

**macOS 14 and newer, Apple silicon (early preview):** get [`Kris-macos.dmg`](https://github.com/amit-ksh/kris/releases/latest/download/Kris-macos.dmg), open it and drag Kris into Applications.
It is not notarised by Apple, so macOS stops it the first time: open System Settings, Privacy & Security, and choose Open Anyway, only if you got it from the Releases page. Then allow Accessibility, Screen Recording and Microphone. **Nobody has used it on their own Mac yet.**

**Android 8 and newer (early preview):** get [`Kris-android.apk`](https://github.com/amit-ksh/kris/releases/latest/download/Kris-android.apk). It has been tried on one phone, a Moto G32, and is signed with a debug key. [More about the Android app](android/README.md).

## Start from source (Windows)

1. Install Python 3.11 or newer.
2. Run `setup.bat` once, then `run.bat`.
3. Choose how to sign in: your Sarvam key, `SARVAM_API_KEY` from `.env`, your own agent, or the demo.

To build `dist\Kris\Kris.exe`, run `build.bat`; then `python tools\package.py` makes the installer (needs Inno Setup 6).

On macOS use `./setup.sh` and `./run.sh` (`./build.sh` makes `dist/Kris.app` and `dist/Kris-macos.dmg`), then allow Accessibility, Screen Recording and Microphone. **The macOS version has not been tried on a real Mac.**

## Use

| Key | Does |
|---|---|
| Tap Ctrl+Alt+K | Show or hide Kris. The window you were in is the one it works with |
| Hold Ctrl+Alt+K | Speak, then release to run it. While a task runs, this speaks a correction |
| Hold Ctrl+Alt+D | Dictate into the box you are in |
| Tap Ctrl+Alt+T | Start or end a spoken conversation |
| Ctrl+Alt+. | Stop every running task |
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
- Everyday things in one sentence: "play ... on YouTube", web search, opening well-known sites, volume and playback, minimise, show desktop, screenshot.
- Creative things: it writes and **sings** a short original song, and **draws** in Paint or Excalidraw ("draw Lord Ganesha in paint"), keeping a copy in Pictures\\Kris.
- Talk with it: a spoken conversation through Sarvam, with questions asked and answered aloud. Risky steps still need a click.
- Dictate into any text box, but never into password, OTP or card boxes or a terminal.
- **Ask** about the window in front ("what is this error?") without anything being touched.
- Read a PDF, photo or Word file with Sarvam Document AI; summarise it, question it, or fill a form from it after checking each value.
- Save routines, set reminders and schedule tasks ("every Friday at 6pm ...").
- Run up to three tasks at once with clones, each with its own feather; more wait in a queue.
- Control it from your phone over your own network, if you switch that on.
- An [Android app](android/README.md) that does a task on the phone or shows you how (early preview, tried on one phone).
- Select text in any app and tap the shortcut: translate (11 languages), explain or summarise it, then copy, hear or replace it.
- Takes corrections while it works, keeps a history of what it did, and notifies you if you hid it.
- Can run developer commands (git, Python, npm and the like) if you switch that on; destructive and system commands are refused.
- Asks before anything risky; refuses passwords, banking pages and command-shell windows.
- Sarvam by default with daily limits you can change, or connect any OpenAI-compatible agent.

## Privacy

To do a task, Kris sends the text of the window you are working with, file names it lists, and sometimes a screenshot of that window to your AI provider. Voice goes to Sarvam, as does any document you ask it to read. Selected text is read on your computer when you use the shortcut, and sent only when you pick an action or a task refers to it. Do not use it on a window holding something you would not send to them.

## Develop

```
.venv\Scripts\python -m unittest discover -s tests -t .   # offline tests
.venv\Scripts\python -m tests.live_e2e     # real API, practice window and folder; uses credit
.venv\Scripts\python -m tests.live_apps    # Calculator, Edge, voice, sign-in, own agent; uses credit
.venv\Scripts\python -m tests.live_ui      # remaining app features; scripted model, no credit
.venv\Scripts\python -m tests.live_features  # dictation and two tasks at once, on practice windows; uses credit
.venv\Scripts\python -m tests.offscreen_ui  # interface with no windows shown
.venv\Scripts\python -m tests.live_packaged  # clicks through the demo in dist\Kris\Kris.exe
```

| Path | What it is |
|---|---|
| `app/` | The application |
| `android/` | The Android app |
| `tools/package.py` | Checks the built app and makes the Windows installer (`tools/installer.iss`) |
| `tests/` | Offline tests and the live end-to-end test |
| `design/` | Vrindavan design system; `design/index.html` is the landing page |
| `docs/` | Architecture (text and visual) |

See `docs/ARCHITECTURE.md` for safety rules and known limits.
