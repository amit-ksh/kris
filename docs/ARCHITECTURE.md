# Kris: architecture

Visual version: [architecture.html](architecture.html). This describes the code as built.

## Overview

```mermaid
flowchart LR
  U([User]) -- voice / text --> UI
  subgraph PC["Kris on your computer (Python, PySide6)"]
    UI["UI: HTML in QtWebEngine"] <--> SHELL["main.py: window, tray, hotkeys, pointer, bridge"]
    SHELL --> AGENT["agent.py: look, think, check, act"]
    AGENT --> SAFE["safety.py"] --> TOOLS["tools: screen + files"]
    TOOLS --> PLAT["platforms/: Windows, macOS"]
    TOOLS --> FILES["platforms/files.py"]
    SHELL --> VOICE["voice.py, talk.py, dictate.py"]
    SHELL --> CREW["crew.py: clones and queue"] --> AGENT
    SHELL --> DOCS["documents.py"]
    SHELL --> LATER["routines.py: routines and schedules"]
    SHELL <--> REMOTE["remote.py: HTTPS on your network"]
    SHELL --> STORE["settings, keychain, usage, history"]
  end
  AGENT <--> PROV["providers.py"]
  PROV <--> SARVAM["Sarvam: sarvam-105b-conversations, gemma4, glm5.3-flash"]
  PROV <--> OWN["Your own OpenAI-compatible agent"]
  VOICE <--> SV["Sarvam: saaras:v4, bulbul:v3"]
  DOCS <--> SD["Sarvam Document AI"]
  PHONE([Your phone]) <--> REMOTE
  PLAT <--> APPS[(Apps)]
  FILES <--> DISK[(User folders)]
```

## Modules

| File | Job |
|---|---|
| `app/main.py` | Frameless window, tray and notifications, single instance, global hotkeys, work modes, compact pill, UI bridge |
| `app/cursor.py`, `app/feather.py` | Kris's own pointer (a peacock feather), how it travels and how it moves in each situation |
| `app/ui/` | Sign-in, ask, live steps, approvals, history, settings. Light, dark or automatic; the window is only as tall as its content |
| `app/local.py`, `app/everyday.py` | Requests that need no model: open, scroll, keys, play, search, volume, drawing |
| `app/commands.py` | The rules for terminal commands, and running them |
| `app/draw.py`, `app/svg.py` | Line art to mouse strokes, and saved copies |
| `app/sing.py` | Original songs, re-pitched to a melody |
| `app/agent.py` | One tool call per turn, approvals, questions, stop, step limit |
| `app/tools.py` | Tool schemas given to the model |
| `app/safety.py` | Allow, ask or refuse. Plain code |
| `app/platforms/windows.py` | UI Automation tree, clicks, typing, window-only screenshots |
| `app/platforms/macos.py` | Accessibility API version. **Not tested** |
| `app/platforms/files.py` | List, move, delete (Recycle Bin), undo, inside user folders only |
| `app/providers.py` | Sarvam and custom endpoints |
| `app/voice.py` | Recording, speech to text, speech, and knowing when you have stopped talking |
| `app/talk.py`, `app/dictate.py` | Spoken conversation; dictation into the box you are in |
| `app/documents.py` | Reading a document, questions about it, form filling |
| `app/routines.py` | Saved routines, reminders and scheduled tasks |
| `app/crew.py` | Clones, the queue and the task board |
| `app/remote.py`, `app/ui/phone/` | The phone remote |
| `android/` | The Android app: Do it and Show me how |
| `app/demo.py` | Scripted model over a throwaway folder |
| `app/secrets.py`, `config.py`, `usage.py`, `history.py` | Keys, settings, daily limits, history |

## The loop

1. The window in front when you open Kris becomes the **target**.
2. The model gets the task and the tool list, and picks one tool.
3. `safety.check` returns allow, ask (card in the UI, cancels after 60s) or refuse.
4. The tool runs. Screen actions return a fresh element list. Only the newest screen is kept in the history sent to the model.
5. It ends on `finish`, a plain reply, Stop, the step limit, or the same failure three times.

**While it works** you can type a correction. It is added to the conversation before the next action, a decision already in flight is thrown away, and a pending approval counts as declined. From the small pill, **Correct** (or Ctrl+Alt+K) holds the task until you send or cancel. Stop does not wait for the request in progress.

The model is told the operating system, the date and which shortcut key to use.

**Progress notes.** Each action call carries a few words on what is done and what it adds. Without them the model took a half-finished result for a mistake and undid it: on a five-press Calculator sum, the reasoning model managed about 2 in 6, the conversational model with notes about 8 in 10. Multi-step work is still not fully reliable.

**Forms.** Before Save, or finishing after filling two or more boxes, any box still empty is asked about once, on its own: does the task or the text on screen
have a value for it? Only a value that is really in that text is accepted. A box with nothing to go in it stays empty and the summary says so. A long number or
an email address that is in neither your words nor the screen is sent back to the model, and typed only if you approve it: with no phone number given, the model
used to make one up.

**Memory.** The previous task, what was done and its result are passed to the next task as data (`<earlier>`), for 30 minutes, held in memory only and cleared on sign-out.

**Clicks.** One click on a list, tree or grid item selects it. Double-click and right-click use a real mouse; a right-click keeps the window in front until the menu is used. Menus and dialogs the window opens are read as part of it.

## Working alongside you

Kris acts through accessibility where the app allows it, so your mouse and keyboard stay yours.

| Action | How |
|---|---|
| Press a button, tick, select | UI Automation, no mouse |
| Fill a text box | Value set directly, then read back |
| Scroll | UI Automation where offered |
| Keys, and controls with no such support | Waits until you have paused (0.9s), borrows the window, gives yours back. Gives up after a minute |
| Opening an app | Stays behind if you were busy |

Some apps jump forward when filled or pressed; Kris puts your window back straight away.

| Mode | Behaviour |
|---|---|
| Auto (default) | Shows the pointer when you can see the target window, otherwise reports from the corner |
| Watch | Always shows the pointer |
| Background | No pointer. Progress in a corner pill, a notification (and speech, if on) when it needs you or finishes |

The feather has a movement for each of: thinking, reading, travelling, typing, clicking, keys, opening, scrolling, files, asking, waiting for you, listening, done, failed.

## Do it, Show me, Preview

| Choice | What happens |
|---|---|
| Do it | Kris does the task. Simple commands (English, Hindi, Hinglish) skip the model, go through the same safety check, and hand over to the model if they fail |
| Show me | Guide mode: the feather points, the pill says what to do, you do it. Clicks, typed text and opened apps are noticed (Windows); otherwise press the tick. Also chosen by asking "show me how ..." |
| Preview | One question to the model with no tools: the plan, then **Do it** if you want it |

## On screen

A scan sweeps the window being read and brackets each element actually found. A lock-on closes round the thing about to be pressed. A thin glow runs round the screen edges while Kris works (off in Background mode, or in Settings). All of these are click-through.

**Language.** The app's own text is English. Summaries and questions follow what you wrote or said (English, Hindi, Hinglish or another Indian language); `voice.reply_rule` tells the model which.

## Tap or hold

`app/hotkeys.py` reports press and release. Under 350 ms is a tap (show or hide). Longer is push-to-talk: the island appears without taking focus, and release transcribes and runs, or adds a correction if a task is running. Keys that Kris itself types are marked as injected and ignored.

## Selected text

On a tap or hold, the selection in the window in front is read through accessibility (never by copying; password fields are skipped).

| Action | Goes to |
|---|---|
| Translate | Sarvam `mayura:v1`, line by line, first 4,000 characters |
| Explain, Summarise, Preview | The chat provider, with no tools offered |
| Used by a task | The model must call `read_selection` |

**Replace** re-reads the selection, refuses if it changed or the window is a terminal or banking page, pastes, and puts your clipboard back. Selections and translations are not saved to history.

## Voice

| Way in | What happens |
|---|---|
| Hold Ctrl+Alt+K | One spoken task, or a correction while a task runs. "New task: ..." goes to a clone |
| Tap Ctrl+Alt+T, or the wave button | A conversation: it listens, does or answers, says the result, listens again. "Stop", "bas" or silence ends it |
| Hold Ctrl+Alt+D | Dictation: the words are typed into the box you are in, with no line breaks, leaving the clipboard alone |

The microphone is open only while the pill says so, and closed while Kris speaks. The end of speech is found from
loudness, with a threshold that follows the room. A task started by voice asks its questions aloud and listens for
the answer. Approvals are spoken but never accepted by voice. Dictation is refused for password, OTP and card
boxes, banking pages, terminals and anything that is not a text box. There is no wake word.

## Ask about the screen

**Ask** (or a question such as "what is this error?") sends the window's text to a call with no tools. A screenshot
is used instead when the question is about a picture, chart or colour, or the window has almost no text.

## Documents and forms

PDF, PNG, JPG, TIFF and Word files go to Sarvam Document AI (up to 20 pages); text files are read locally. You are
told before anything is sent. The text is only ever data between `<document>` tags.

**Fill the form in front** lists each box and value first. A value not written that way in the document is left
unticked, as is a box that already holds something. Passwords, OTPs, cards and checkboxes are left to you. Kris only
types: it clicks nothing, so it cannot submit. When a task reads a document through `read_document`, that needs
your approval, and so does each thing typed afterwards.

## Routines and schedules

A routine is a saved task run by name. "every Friday at 6pm ..." or "remind me in 20 minutes ..." is confirmed
before it is saved. Times may be in words, in English or Hindi ("at half past six in the evening", "शाम साढ़े छह बजे"); if none was understood the
card says that you gave no exact time. Schedules run only while Kris runs; a run more than five minutes late is reported, not run. A
scheduled task starts with **no window selected**, so it cannot act on whatever you have open, and its approvals
wait 30 minutes.

## Clones

The first task runs as before. Up to two more run beside it, each with its own window control, agent and coloured
feather; the rest queue. They share the daily limits.

- One keyboard and mouse: a lock makes those steps take turns, still waiting until you pause.
- No two tasks in one window: a working task's window is refused to the others, and so are its menus and dialogs.
- Approvals name the clone and are shown one at a time on the board; a waiting clone blocks nothing else.

Two tasks in the same single-window app cannot both work: the second is told to wait.

## Phone remote

Off until switched on in Settings. An HTTPS server on the home-network address, answering private addresses only,
with a certificate made on your computer (the phone warns once; compare the fingerprint).

| Guard | How |
|---|---|
| Pairing | A six-digit code, valid 3 minutes, one use, gone after 5 wrong tries |
| Sessions | Random token in a Secure, HttpOnly, SameSite=Strict cookie; only its hash is stored; removable |
| Other web pages | The `Host` header must match, and changes need a custom header and JSON |
| Reach | No settings, files or keys: only tasks, their status, approvals, notes and stop |

A paired phone can approve risky steps, as you asked for it to. Remove it in Settings if it is lost. If Windows
asks, allow Kris on private networks only.

## Android

`android/` has two modes. Do it opens apps, taps and types through an accessibility service; Show me how only points and
speaks. `Core.java` holds the rules and has no Android code, so it is tested on a computer: what is off limits, what
asks first, what is blanked, and the conversation with the model. A separate question, "has each part happened?", decides
when a task is done, because with tools in hand the model tends to carry on. `KrisService.java` reads and acts,
`Stage.java`, `Feather.java` and `Island.java` draw. See [android/README.md](../android/README.md). It has been tried on
one phone, a Moto G32 with Android 13.

## Release

`build.bat`, then `python tools/package.py`: it drops Qt's developer tools, looks through every file and the code
packed inside the program for your key, user folder, email and settings files, and only then makes the
installer, `dist\Kris-setup.exe` (`tools/installer.iss`, Inno Setup). It installs for the current user without
administrator rights. The Mac disk image is built by `.github/workflows/macos.yml` on GitHub's Mac, which also installs
and opens it. Neither is signed with a paid certificate.

## Tools

`get_screen`, `look_at_screen`, `open_app`, `click`, `type_text`, `press_keys`, `scroll`, `list_files`, `move_files`, `delete_files`, `read_selection`, `read_document`, `ask_user`, `finish`, and `run_command` when you switch it on. There is no shell.

## Everyday, drawing and singing

**Everyday** (`everyday.py`): playing on YouTube, searching, opening well-known sites, volume, playback, window and
screenshot keys are recognised by pattern in English and Hinglish and run as one fixed step. An address built from
your own words opens at once; one the model chooses is shown to you first. On YouTube the first ordinary result is
picked, past the advertisements.

**Drawing** (`draw.py`, `svg.py`): `glm5.3-flash` on Sarvam (`gemma4` as backup) returns line art as SVG; only its
geometry is read. A plain "draw ... in paint" runs open, pick the pencil, draw, stop, with no model deciding the
steps. It stays inside the canvas, lets go if you move the mouse, never drags over files, and asks before drawing on
a saved picture. Every drawing is kept in `Pictures/Kris`. Famous works are impressions in line, not copies.

**Singing** (`sing.py`): a short original song is written and spoken, then re-pitched (TD-PSOLA) to a tune in raga
Bhupali over a drone. Existing lyrics are not reproduced.

## Terminal commands

Off by default. Switched on in Settings, which neither the model nor the phone can reach. `app/commands.py` decides:

| Rule | Detail |
|---|---|
| No shell | One program with its arguments. Pipes, redirects and chaining are refused |
| Listed programs only | git, python, pip, node, npm, go, java, cargo, dotnet, winget (list and search), a few read-only system tools, `code`. Anything else is refused |
| Destructive forms | Refused: force push, `git reset --hard`, `git clean`, `pip uninstall`, global npm installs, `python -c`, `node -e`, and the like |
| Folders | Nothing outside your folders and the chosen command folder; a drive, your home folder or a system folder cannot be chosen |
| Approval | Read-only commands run. Everything else shows the exact command and waits, **at the computer**: not by voice or phone |
| Limits | Never as administrator, no keyboard input, 120 s, Stop ends it, keys and tokens removed from its environment |

**What this cannot do:** look inside a script or package you approve. `python x.py`, `npm run` and `pip install` can do
anything your account can. The approval card shows the command, and for npm the script it runs.

## Providers

| | Sarvam (default) | Own agent |
|---|---|---|
| Endpoint | `api.sarvam.ai/v2` | Any OpenAI-compatible `/chat/completions` |
| Model | `sarvam-105b-conversations`, `gemma4` for screenshots | Yours; needs tool calling |
| Key | Keychain or `SARVAM_API_KEY` | Keychain; optional for local servers |
| Address rule | fixed | https, or http for localhost only |
| Daily limits | 40 tasks, 400 requests, 400k tokens, 60 document pages (editable) | none (step limit still applies) |

The limits are counted on this computer to protect your own credits. They are not a server-side quota.

## Safety

| Verdict | When |
|---|---|
| Refuse | Password, OTP, card fields; banking pages; shells, terminals, REPLs (also never picked when opening an app); Win+R and similar; opening a program or script by double-click; "Run as administrator" |
| Ask | Reading a document; typing anything after one was read; send, pay, delete, submit and similar labels (English and some Hindi); moving or deleting files; replacing text already in a field or spreadsheet cell; opening anything from File Explorer or the desktop (double-click, Enter, Open); Enter in chat or mail windows; typing in or jumping to a browser address bar |
| Allow | Everything else |

- A mouse click (used only when accessibility offers no way) lands only if the target app is what is under the pointer.
- Pressing and filling by accessibility also work while the target is behind your window; the same allow, ask, refuse check applies.
- Screen and file text is marked as untrusted data in the prompt.
- Approving needs a click or Ctrl+Enter, so a stray Enter approves nothing.
- Stop: button, Esc, or Ctrl+Alt+. (takes effect before the next action).

**Limits:** label matching can miss an icon-only or unusually named button. A terminal embedded inside another app (for example an editor) is not recognised. While Kris borrows the window for key presses (a fraction of a second), your typing can land in it.

## What leaves the computer

| Data | When | To |
|---|---|---|
| Task text, element names and values of the target window | Each step | Chat provider |
| File names in folders Kris lists | File tasks | Chat provider |
| Screenshot of the target window, password fields blacked out | Only if asked for and allowed | Vision model |
| Selected text | Only when you pick an action, or a task refers to it | Translation or chat provider |
| Recorded audio, 29s at most | Only while you hold a shortcut, between mic clicks, or while a conversation says it is listening | Sarvam speech-to-text |
| Result text | If spoken replies are on, or in a conversation | Sarvam text-to-speech |
| What to draw or sing about | When you ask | A Sarvam-hosted model, then text-to-speech for songs |
| What you search or play | When you ask | YouTube or Google, in your own browser |
| A document you pick | After you agree | Sarvam Document AI, then its text to the chat provider |
| Board: tasks, steps, approvals | Only if the phone remote is on | Your paired phone, over your network |

Settings, history and usage stay in `%APPDATA%\Kris` (macOS: `~/Library/Application Support/Kris`).

## Testing

| Check | State |
|---|---|
| `python -m unittest discover -s tests -t .` | 122 offline tests, including the refusals for terminal commands |
| `python -m tests.offscreen_ui` | 62 checks: the real interface drawn off-screen: every view, voice, documents, schedules, clones, the phone page, commands, songs; takes no focus |
| `python -m tests.live_e2e` | 17 checks: real app and Sarvam on a practice window and folder: tasks, correction, selection, translation, hold-to-talk |
| `python -m tests.live_apps` | 29 checks: cells, double-click, right-click menu, File Explorer, Calculator, Edge (including selected text), focus, sign-in, voice from the mic button, own agent |
| `python -m tests.live_ui` | 40 checks: work modes, question card, Stop, correction, tap and hold, selected text, keys, delete, scroll, settings, limits, history, window, tray, notification, second launch, mic and expiry (scripted model, no credit) |
| `python -m tests.live_features` | 8 checks: dictation into a practice box, and two tasks at once in two programs |
| `python -m tests.live_desktop` | 20 checks: dictation into Notepad and a browser, a form filled from a picture, opening a file, two tasks in two windows of one program, a search in the default browser |
| `python -m tests.live_creative` | 7 checks: drawings in Paint and Excalidraw, saved to Pictures |
| `python -m tests.live_everyday` | 7 checks: YouTube, pause, minimise, maximise, volume, screenshot |
| `python -m tests.live_packaged` | 6 checks: clicks through the demo in `Kris.exe` and reopens it, the way a user would |
| `python android/build.py test --live` | 10 checks of the Android app's logic on a computer |
| Window tests | Take keyboard focus: do not type while they run |
| Packaged `Kris.exe` | Built, launched and clicked through |
| Multi-step button pressing | Not reliable every time: a sum on Calculator has failed in some runs |
| Spoken input from a real microphone | Not verified: the test signal was near silent. Kris now says so, and Settings can pick another microphone |
| A signed-in mail account | Not tested; mail was a practice page in real Edge |
| Own agent | A separate local server, and `qwen38-27b` through a compatible endpoint. No Ollama or LM Studio |
| macOS | Offline tests and the adapter import pass on GitHub's Mac runner. **Never used on a real Mac** |
| Phone remote and Android | Tested on this computer only. **Not tried on a real phone** |
