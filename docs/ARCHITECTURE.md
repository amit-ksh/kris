# Kris: architecture

Visual version: [architecture.html](architecture.html). This describes the code as built.

## Overview

```mermaid
flowchart LR
  U([User]) -- voice / text --> UI
  subgraph PC["Kris on your computer (Python, PySide6)"]
    UI["UI: HTML in QtWebEngine"] <--> SHELL["main.py: window, tray, hotkeys, overlay, bridge"]
    SHELL --> AGENT["agent.py: look, think, check, act"]
    AGENT --> SAFE["safety.py"] --> TOOLS["tools: screen + files"]
    TOOLS --> PLAT["platforms/: Windows, macOS"]
    TOOLS --> FILES["platforms/files.py"]
    SHELL --> VOICE["voice.py"]
    SHELL --> STORE["settings, keychain, usage, history"]
  end
  AGENT <--> PROV["providers.py"]
  PROV <--> SARVAM["Sarvam: sarvam-105b, gemma4"]
  PROV <--> OWN["Your own OpenAI-compatible agent"]
  VOICE <--> SV["Sarvam: saaras:v4, bulbul:v3"]
  PLAT <--> APPS[(Apps)]
  FILES <--> DISK[(User folders)]
```

## Modules

| File | Job |
|---|---|
| `app/main.py` | Frameless window, tray and notifications, single instance, global hotkeys, highlight ring, compact pill, UI bridge |
| `app/ui/` | Sign-in, ask, live steps, approvals, history, settings. Light, dark or automatic; the window is only as tall as its content |
| `app/agent.py` | One tool call per turn, approvals, questions, stop, step limit |
| `app/tools.py` | Tool schemas given to the model |
| `app/safety.py` | Allow, ask or refuse. Plain code |
| `app/platforms/windows.py` | UI Automation tree, clicks, typing, window-only screenshots |
| `app/platforms/macos.py` | Accessibility API version. **Not tested** |
| `app/platforms/files.py` | List, move, delete (Recycle Bin), undo, inside user folders only |
| `app/providers.py` | Sarvam and custom endpoints |
| `app/voice.py` | Push-to-talk and spoken replies |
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

## Tap or hold

`app/hotkeys.py` reports press and release. Under 350 ms is a tap (show or hide). Longer is push-to-talk: the island appears without taking focus, and release transcribes and runs, or adds a correction if a task is running. Keys that Kris itself types are marked as injected and ignored.

## Selected text

On a tap or hold, the selection in the window in front is read through accessibility (never by copying; password fields are skipped).

| Action | Goes to |
|---|---|
| Translate | Sarvam `mayura:v1`, line by line, first 4,000 characters |
| Explain, Summarise | The chat provider, with no tools offered |
| Used by a task | The model must call `read_selection` |

**Replace** re-reads the selection, refuses if it changed or the window is a terminal or banking page, pastes, and puts your clipboard back. Selections and translations are not saved to history.

## Tools

`get_screen`, `look_at_screen`, `open_app`, `click`, `type_text`, `press_keys`, `scroll`, `list_files`, `move_files`, `delete_files`, `read_selection`, `ask_user`, `finish`. There is no shell or run-command tool.

## Providers

| | Sarvam (default) | Own agent |
|---|---|---|
| Endpoint | `api.sarvam.ai/v2` | Any OpenAI-compatible `/chat/completions` |
| Model | `sarvam-105b`, `gemma4` for screenshots | Yours; needs tool calling |
| Key | Keychain or `SARVAM_API_KEY` | Keychain; optional for local servers |
| Address rule | fixed | https, or http for localhost only |
| Daily limits | 40 tasks, 400 requests, 400k tokens (editable) | none (step limit still applies) |

The limits are counted on this computer to protect your own credits. They are not a server-side quota.

## Safety

| Verdict | When |
|---|---|
| Refuse | Password, OTP, card fields; banking pages; shells, terminals, REPLs (also never picked when opening an app); Win+R and similar |
| Ask | Send, pay, delete, submit and similar labels (English and some Hindi); moving or deleting files; replacing text already in a field; Enter in chat or mail windows; typing in or jumping to a browser address bar |
| Allow | Everything else |

- Clicks only land if the target app is what is under the pointer.
- Screen and file text is marked as untrusted data in the prompt.
- Approving needs a click or Ctrl+Enter, so a stray Enter approves nothing.
- Stop: button, Esc, or Ctrl+Alt+. (takes effect before the next action).

**Limits:** label matching can miss an icon-only or unusually named button. A terminal embedded inside another app (for example an editor) is not recognised. If you type while Kris is acting, your keys can land in the same window.

## What leaves the computer

| Data | When | To |
|---|---|---|
| Task text, element names and values of the target window | Each step | Chat provider |
| File names in folders Kris lists | File tasks | Chat provider |
| Screenshot of the target window, password fields blacked out | Only if asked for and allowed | Vision model |
| Selected text | Only when you pick an action, or a task refers to it | Translation or chat provider |
| Recorded audio, 29s at most | Only between the two mic clicks. Dropped if you leave the screen, or if it is silent | Sarvam speech-to-text |
| Result text | If spoken replies are on | Sarvam text-to-speech |

Settings, history and usage stay in `%APPDATA%\Kris` (macOS: `~/Library/Application Support/Kris`).

## Testing

| Check | State |
|---|---|
| `python -m unittest discover -s tests -t .` | 41 offline tests |
| `python -m tests.live_e2e` | 17 checks: real app and Sarvam on a practice window and folder: tasks, correction, selection, translation, hold-to-talk |
| `python -m tests.live_apps` | 18 checks: Calculator, Edge (including selected text), focus, sign-in, voice from the mic button, own agent |
| `python -m tests.live_ui` | 35 checks: question card, Stop, correction, tap and hold, selected text, keys, delete, scroll, settings, limits, history, window, tray, notification, second launch, mic and expiry (scripted model, no credit) |
| `python -m tests.live_packaged` | 6 checks: clicks through the demo in `Kris.exe` and reopens it, the way a user would |
| Packaged `Kris.exe` | Built and launched |
| Spoken input from a real microphone | Not verified: the test signal was near silent. Kris now says so, and Settings can pick another microphone |
| A signed-in mail account | Not tested; mail was a practice page in real Edge |
| Own agent | A separate local server, and `qwen38-27b` through a compatible endpoint. No Ollama or LM Studio |
| macOS | **Never run on a Mac.** Adapter logic is tested with stand-ins; `.github/workflows/tests.yml` will run on macOS once pushed |
