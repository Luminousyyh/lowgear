<p align="center">
  <img src="assets/logo.svg" width="76" alt="Lowgear logo">
</p>

<h1 align="center">Lowgear</h1>

<p align="center">
  <strong>Your desktop, in low gear.</strong><br>
  An open-source desktop agent that looks, proposes, asks, then acts — one step at a time.
</p>

<p align="center">
  <a href="https://github.com/Luminousyyh/lowgear/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/Luminousyyh/lowgear/actions/workflows/ci.yml/badge.svg"></a>
  <a href="https://github.com/Luminousyyh/lowgear/actions/workflows/pages.yml"><img alt="Pages" src="https://github.com/Luminousyyh/lowgear/actions/workflows/pages.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-2f6b4f"></a>
  <img alt="Python 3.11+" src="https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13-1f211d">
</p>

<p align="center">
  <a href="https://luminousyyh.github.io/lowgear/">Homepage</a> ·
  <a href="docs/architecture.md">Architecture</a> ·
  <a href="docs/safety.md">Safety</a> ·
  <a href="docs/providers.md">Providers</a> ·
  <a href="README.zh-CN.md">中文</a>
</p>

## [Download for Windows x64 ↓](https://github.com/Luminousyyh/lowgear/releases/download/v0.6.0/Lowgear-Windows-x64.zip)

**Windows 10 / 11 · Portable ZIP · Python included**

[All downloads and SHA-256 checksums](https://github.com/Luminousyyh/lowgear/releases/tag/v0.6.0) · [Troubleshooting](docs/download.md) · [Python wheel](https://github.com/Luminousyyh/lowgear/releases/download/v0.6.0/lowgear-0.6.0-py3-none-any.whl)

1. **Extract All** and open **Lowgear.exe**. Keep the `_internal` folder beside it.
2. Click **Offline demo**, then **Report**. Watch a note being created and saved on a simulated desktop. No credentials, internet, or changes to your real desktop.
3. For an on-device task choose **Model → Use local Qwen2.5**. Choose **Local EN** or **本地中文** in **Options** and install the speech pack. Select one or two windows using **Entire display**. Choose **Agent cursor** and start **Live voice**. [Setup, permissions and test results](docs/private-voice.md).
4. For a hosted vision model choose **Model**. Enter a vision model ID, base URL and any required key. **Test sample** sends a generated image to the server and may incur charges. **Use for session** applies the settings until you quit.
5. Close private windows. Try **Preview** for one proposal or **Guide** for on-screen directions. **Drive** and **Agent cursor** ask you to approve each action. Press **Stop** or double Esc to stop.

### A small panel for everyday tasks

<img src="site/pocket.png" width="43%" alt="Lowgear floating window"> <img src="site/approval.png" width="43%" alt="Verifying the destination and value in a real two-window task">

A separate cursor shows the target of an accessible control operation. Keep your mouse free, move it to take over, and resume after checking the app. Drive still uses your physical pointer. Private tasks can use one selected window or an explicitly chosen pair. The on-device controls planner does not take screenshots.

Open with **Ctrl+Shift+Space**. Type your request or hold **Ctrl+Alt+Space** to dictate. Press Enter and switch to your app during the three-second countdown. Enter a correction while it works to replace the pending step. The **Control desk** link opens the full preview and logs.

[Walk through the panel, voice setup and limitations](docs/panel.md)

Windows may show a warning for the unsigned build. Check the [download guide](docs/download.md). The tray menu reopens the window or quits the process. The terminal command in the ZIP is `.\lowgear-cli.exe`.

<p align="center">
  <img src="assets/loop.svg" alt="The Lowgear loop: observe, plan, gate, act, record, then take a fresh screenshot." width="900">
</p>

Lowgear is a small, readable desktop agent for Windows. Give it a goal, connect any vision-capable
OpenAI-compatible model, and it works through the task **one action at a time**: look at a fresh
screenshot, propose a single click or keystroke, wait for your approval, carry it out, and write
down what happened.

The default `lowgear run` command proposes one action. Select `--live` or an explicit mode to go further. Each step ends
up in a local trace and a shareable HTML report. On Windows you can drive it from the terminal or
from a native **control desk** with a live screen preview, in-window Approve / Decline buttons, a
one-click STOP, optional spoken goals, and a global **double-tap Esc** emergency stop.

> **v0.4 scope.** Lowgear is not a sandbox. Windows 10/11 is the primary platform. It has
> four modes (**dry-run, drive, background, guide**), a Realtime voice session plus a turn-taking
> voice fallback, TTS replies, MCP server, tray icon, push-to-talk, API-key/OS-keyring providers,
> and Codex/ChatGPT account reuse. Realtime audio/video is verified with local protocol fixtures;
> a real Realtime provider needs a key/model that supports it. Read [Safety](docs/safety.md) first.

## Python quickstart

For Windows, macOS or Linux with Python 3.11–3.13 and pipx. The Windows ZIP already includes the runtime and CLI.

```bash
pipx install "https://github.com/Luminousyyh/lowgear/releases/download/v0.6.0/lowgear-0.6.0-py3-none-any.whl"
lowgear demo
lowgear doctor
```

`lowgear demo` runs a deterministic note-taking scenario in a **simulated desktop**. It uses no
network and never moves your real mouse or types on your keyboard. It writes a trace, annotated
screenshots, and a self-contained report under `runs/`. Open the printed `report.html` in a browser.

Open the desktop control desk (Windows, macOS, Linux with Tk):

```bash
lowgear app
```

Prefer a virtual environment?

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install "https://github.com/Luminousyyh/lowgear/archive/refs/tags/v0.6.0.zip"
lowgear demo
```

## Give it a real goal

Set a vision-capable model and run the same command you would say out loud:

```bash
export LOWGEAR_MODEL="your-vision-model"
export LOWGEAR_API_KEY="..."          # not needed for local servers
lowgear run "Open Notepad and type a short reminder to stretch."
```

That is a **dry run**. Lowgear captures your screen, asks the model for the first step, prints the
proposal, and stops. Nothing is clicked or typed. When the proposal looks right, add `--live`:

```bash
lowgear run "Open Notepad and type a short reminder to stretch." --live
```

In live mode the default is `--confirm all`: before every action Lowgear shows the proposed action
and a one-line reason, and waits for `y`. Pressing Enter, answering `n`, or running without an
interactive terminal declines the step and ends the run. In a live run, **double-tap Esc anywhere**
(or press the red STOP button in the control desk) stops before the next action.

Run `lowgear app` and select **Control desk** to open the full window:

<p align="center">
  <img src="assets/control-desk.png" alt="Lowgear Control Desk: goal field, screen preview, proposal card with Approve & act / Decline, STOP button, and run log." width="860">
</p>

The control desk runs the same loop and writes the same traces and reports. It adds a live preview
of exactly what the model sees, in-window approval, a one-click STOP, and a **Speak goal** button.

**Voice goal (optional).** The Windows ZIP includes the audio libraries. Python installs can add the voice extra in a virtual environment. Both need a microphone and a speech endpoint.

```bash
python -m pip install "lowgear[voice] @ https://github.com/Luminousyyh/lowgear/archive/refs/tags/v0.6.0.zip"
export LOWGEAR_STT_MODEL="whisper-1"     # or a local speech model on your endpoint
lowgear run --voice --live
```

Lowgear records 5 seconds (`--voice-seconds`), sends the WAV to `{LOWGEAR_BASE_URL}/audio/transcriptions`,
and uses the transcript as the goal. Audio is sent only for that request and is not saved in the
trace. See [docs/providers.md](docs/providers.md#voice-goals).

<details>
<summary>What a run looks like</summary>

```text
lowgear 0.6.0 · live · model your-vision-model · backend desktop

Step 1: observed 1280x800 screenshot
  propose  click at (42, 18)
           why: Open the Start menu to find Notepad.
  gate     Every live action is confirmed in 'all' mode.
           click(42, 18)
  Execute this step? [y/N] y
  result   [ok] Clicked at (84, 36).

Step 2: observed 1280x800 screenshot
...
```

The model sees the screenshot with a 100 px grid and answers with exactly one JSON action.
Coordinates are pixels in that image; Lowgear maps them back to your screen.

</details>

## Safety, first

Lowgear is deliberately slow because it is touching a real desktop.

- **Dry run by default.** The default `lowgear run` proposes one step. Specifying a live mode can execute actions.
- **Approval before action.** Live mode defaults to `--confirm all`. `--confirm risky` auto-approves
  plain clicks, scrolling, and waits, but asks before typing, dragging, right-clicking, or shortcuts
  with a modifier. `--confirm none` must be requested explicitly.
- **Hard refusals stay on.** `ctrl+alt+delete` is refused in every mode, and an action can never
  leave the observed screenshot bounds.
- **Bounded runs and an emergency stop.** 15 steps by default (hard maximum 50), waits capped at 5
  seconds, typed text capped at 2,000 characters. `Ctrl+C` interrupts; in a live run, double-tapping
  Esc anywhere (or STOP in the control desk) stops before the next action. A stop is cooperative: an
  in-flight model request finishes before Lowgear exits.
- **Local, opt-in records.** Traces stay in `runs/`. Screenshots are not saved unless you pass
  `--save-screenshots`; typed text is redacted unless you pass `--record-text`. There is no
  telemetry.
- **Model credentials.** Model setup uses a session-only key. The CLI supports environment variables
  and provider-specific credential storage. See [authentication](docs/auth.md).

These controls reduce risk; they do not make the agent safe to leave unattended on a machine with
valuable data. Clicking a "Delete" button looks like any other click, and text visible on screen is
sent to the model you configure. Lowgear is not a sandbox. For sensitive work, point it at a local
model and read [docs/safety.md](docs/safety.md).

## What is in the box

- **One step at a time.** A fresh screenshot for every decision, one JSON action per turn, no
  streaming video and no parallel actions.
- **Any vision model behind an OpenAI-compatible API.** OpenAI, OpenRouter, Ollama, LM Studio,
  vLLM, or your own gateway. No provider SDK; just `urllib`.
- **Two ways to watch it think.** Dry runs without input, then live runs with an approval gate that
  shows the model's reason for each step.
- **A native control desk.** A Tkinter window with the model's annotated view, in-window approval,
  one-click STOP, run log, and report launcher. It uses the same loop, policy, and trace as the CLI.
- **Voice goals and a global emergency stop.** Record a short spoken goal through an
  OpenAI-compatible speech-to-text endpoint, and double-tap Esc anywhere to stop a live run.
- **Traces you can read.** JSONL events plus a self-contained HTML report with annotated
  screenshots, policy decisions, confirmations, and results.
- **A small core.** Standard library CLI and HTTP, Pillow for pixels, PyAutoGUI for input,
  `pyperclip` for Unicode typing, `pynput` for the global hotkey, and Tkinter for the window. Every
  module is meant to be read in one sitting.

## New in v0.3 — Live Desk

- **Four modes** — `--mode dry-run | drive | background | guide`:
  - **drive** is the v0.2 mouse/keyboard backend (`--live` still means drive).
  - **background** reads the foreground window's UI Automation tree and acts through `invoke`,
    `set_value`, `toggle`, `select`, `focus` without moving the pointer or typing into other apps.
    Password fields are never read or filled; unsupported controls fail explicitly. Needs
    `python -m pip install "lowgear[background] @ https://github.com/Luminousyyh/lowgear/archive/refs/tags/v0.6.0.zip"`. See [docs/modes.md](docs/modes.md).
  - **guide** draws click/type annotations on a click-through overlay with Next/Stop and never sends
    input.
- **Realtime live voice** — `lowgear live --engine realtime` connects to the OpenAI Realtime
  WebSocket protocol: streaming PCM16 microphone audio, spoken replies, change-gated screen frames,
  `computer_action` / `look` tools, barge-in, and policy/confirmation before actions. Needs
  `python -m pip install "lowgear[realtime] @ https://github.com/Luminousyyh/lowgear/archive/refs/tags/v0.6.0.zip"` and a realtime model.
- **Turn-taking fallback** — `lowgear live --engine fallback` uses VAD → STT → the existing loop →
  TTS, so any STT + vision planner works. `--engine` is selectable in the control desk too.
- **TTS** — system speech (Windows SAPI / macOS `say` / `espeak`/`spd-say`) or OpenAI-compatible
  `/audio/speech`; `lowgear run --speak` and live sessions speak summaries.
- **Providers and accounts** — `--provider deepseek:deepseek-flash`, `openai:<model>`,
  `openrouter:<model>`, `ollama:<model>`, `chatgpt:`, etc.; `lowgear models`, `lowgear auth
  set-key/status/clear/login codex`; API keys from env or OS keyring, never config/trace/log.
  `chatgpt:` reuses the signed-in Codex CLI (official login, token refresh, read-only `codex exec`),
  no token copying. See [docs/auth.md](docs/auth.md).
- **MCP server** — `lowgear mcp` (stdio; optional loopback HTTP with bearer token) exposes
  `lowgear_status`, `lowgear_list_modes`, `lowgear_observe`, `lowgear_run_task`, `lowgear_stop`.
  Live modes require `--allow-live`; confirm-required steps are declined unless `--confirm none`
  is explicit. See [docs/mcp.md](docs/mcp.md).
- **Tray and push-to-talk** — the control desk minimizes to a system tray (open/stop/guide/live/
  quit); hold `ctrl+alt+space` (`LOWGEAR_PTT_HOTKEY`) anywhere to record a spoken goal into the
  desk. The desk adds Mode, Confirm, Live engine selectors and a Live voice button. See
  [docs/live.md](docs/live.md).

## Install

**pipx (recommended for the CLI):**

```bash
pipx install "https://github.com/Luminousyyh/lowgear/archive/refs/tags/v0.6.0.zip"
```

**pip in a virtual environment:**

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install "https://github.com/Luminousyyh/lowgear/archive/refs/tags/v0.6.0.zip"
```

**With voice support:**

```bash
pipx install "lowgear[voice] @ https://github.com/Luminousyyh/lowgear/archive/refs/tags/v0.6.0.zip"
# or, in a virtual environment: pip install "lowgear[voice] @ https://github.com/Luminousyyh/lowgear/archive/refs/tags/v0.6.0.zip"
```

**From a clone (for development):**

```bash
git clone https://github.com/Luminousyyh/lowgear.git
cd lowgear
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
pytest
lowgear demo
```

Lowgear is distributed through GitHub Releases as a Windows ZIP, a Python wheel and source archives.

## Use any model

Lowgear sends one request per step to `{LOWGEAR_BASE_URL}/chat/completions` with the screenshot as
an `image_url` data URL. The model must accept image input in OpenAI's content-part format.

| Endpoint | `LOWGEAR_BASE_URL` | Notes |
| --- | --- | --- |
| OpenAI | `https://api.openai.com/v1` (default) | Set `LOWGEAR_API_KEY`. Use a vision-capable model. |
| OpenRouter | `https://openrouter.ai/api/v1` | Set `LOWGEAR_API_KEY`; pick a model that accepts images. |
| Ollama | `http://localhost:11434/v1` | No key needed. Use a local vision model, e.g. pull one first. |
| LM Studio | `http://localhost:1234/v1` | No key needed. Start the local server with a vision model loaded. |
| vLLM / other | `http://localhost:8000/v1` | Any server that implements OpenAI-style chat completions with images. |

```bash
# OpenAI
export LOWGEAR_MODEL="your-vision-model"
export LOWGEAR_API_KEY="sk-..."

# A local Ollama server (no key, no screen data leaves the machine)
export LOWGEAR_BASE_URL="http://localhost:11434/v1"
export LOWGEAR_MODEL="your-local-vision-model"
```

PowerShell uses `$env:LOWGEAR_MODEL = "..."` instead of `export`. `--model` and `--base-url` override
the environment for one run. See [docs/providers.md](docs/providers.md) for a local example and
troubleshooting.

> The model you choose receives the screenshot, your goal, and brief recent step results. Screen
> content is treated as untrusted by the prompt, but prompt injection is still a model risk. Prefer
> a local endpoint if your screen shows private material.

## Commands

```text
lowgear run [GOAL] [--live | --mode dry-run|drive|background|guide] [--confirm all|risky|none]
                 [--provider VENDOR:MODEL] [--model NAME] [--base-url URL] [--speak]
                 [--max-steps N] [--max-width PX] [--out DIR] [--no-hotkey]
                 [--voice] [--voice-seconds S] [--stt-model NAME]
                 [--save-screenshots] [--record-text]
lowgear live [--engine realtime|fallback] [--mode drive|background|guide] [--confirm ...]
lowgear app [--goal GOAL]
lowgear mcp [--allow-live] [--confirm ...] [--http 127.0.0.1:8766]
lowgear models
lowgear auth set-key|clear|status|login codex
lowgear demo [--out DIR]
lowgear report RUN_DIR [--open]
lowgear doctor
```

| Command | What it does |
| --- | --- |
| `lowgear app` | Control desk: modes, live preview, in-window approval, STOP, voice goal, live voice, tray. |
| `lowgear live` | Continuous voice session (Realtime WebSocket or turn-taking fallback). |
| `lowgear mcp` | MCP server over stdio or loopback HTTP; read-only unless `--allow-live`. |
| `lowgear models` / `lowgear auth ...` | Provider status, key storage, Codex/ChatGPT login. |
| `lowgear run --mode background` | UI Automation element actions; pointer never moves. |
| `lowgear run --mode guide` | Overlay annotations only; no input is sent. |
| `lowgear demo` | Runs the offline simulated desktop. No network, no API key, no real input. |
| `lowgear run GOAL` | Dry run: observe, ask the model for step one, print the proposal. |
| `lowgear run GOAL --live` | Execute after approval according to `--confirm`; double-tap Esc stops before the next action. |
| `lowgear run --voice --live` | Record a short spoken goal, transcribe it, then run it. Needs the `voice` extra. |
| `lowgear report RUN_DIR` | Rebuild `report.html` from `trace.jsonl`. |
| `lowgear doctor` | Check Python, GUI and input libraries, Tkinter, screen capture, model env, and the run directory. It never sends input. |

Useful variations:

```bash
# Control desk: preview, Approve / Decline, STOP, optional voice goal.
lowgear app

# Review only proposals; nothing is executed.
lowgear run "Summarize the open browser tab" --model your-vision-model

# Let plain clicks through automatically, confirm typing and shortcuts.
lowgear run "Rename report.txt to notes.txt" --live --confirm risky

# Explicitly turn confirmations off, with a short leash.
lowgear run "Close the calculator" --live --confirm none --max-steps 6

# Keep annotated screenshots and typed text in the trace for debugging.
lowgear run "..." --live --save-screenshots --record-text

# Rebuild and open the report from an earlier run.
lowgear report runs/20260101-120000-example --open
```

Exit codes: `0` finished or planned, `1` error, `2` declined at the approval gate, `3` step limit
reached, `130` interrupted. In practice, check the summary line and the report.

## How it works

```mermaid
flowchart LR
    G([Goal]) --> O[Observe<br/>primary screen, 100 px grid]
    O --> P[Plan<br/>one JSON action]
    P --> K{Policy}
    K -- deny --> L[Record refusal]
    K -- confirm --> H{You approve?}
    H -- no --> S[Stop]
    K -- allow --> A[Act<br/>mouse / keyboard]
    H -- yes --> A
    A --> R[Record<br/>result + screenshot policy]
    L --> O
    R --> O
    O -. finish .-> D([Report + trace])
```

1. **Observe.** `ImageGrab` captures the primary display, Lowgear scales it to 1280 px wide, draws a
   100 px coordinate grid, and encodes it as JPEG.
2. **Plan.** The provider sends the image, the goal, and the last few results to the model. The
   reply is parsed as exactly one action from a small vocabulary: `click`, `double_click`,
   `right_click`, `drag`, `scroll`, `type`, `key`, `wait`, or `finish`.
3. **Gate.** The action is validated against the observed image and checked by the policy. A
   confirmation callback runs in the CLI when required; a missing or non-interactive terminal
   counts as "no".
4. **Act.** The desktop backend maps screenshot pixels to screen pixels and calls PyAutoGUI. Text
   is pasted through the clipboard, then the previous clipboard text is restored.
5. **Record.** Every observation, proposal, policy decision, confirmation, and result is appended
   to `trace.jsonl`. At the end Lowgear writes a self-contained `report.html`.

The core is a few small modules: `loop.py` owns the bounded state machine, `policy.py` owns
approval rules, `providers/` and `backends/` are swappable contracts, and `trace.py`/`report.py`
own the record. Read [docs/architecture.md](docs/architecture.md) for the map and
[docs/extending.md](docs/extending.md) for adding a provider or backend.

## What leaves your computer

- Offline demo uses only a scripted provider and generated images. Its report contains simulated screenshots.
- Test sample sends a generated image and sample goal to the selected planner.
- Real planning sends the annotated screen, task and recent results to your model. A dry run shares the same input as live planning.
- Voice features may send microphone audio, screen frames and text to your chosen services. See [live voice](docs/live.md).
- Traces and reports stay on disk. Treat them as private. Goals, replies and screen content can contain sensitive information even when typed text is redacted. Real task screenshots are saved only when requested.

## Platform support

| Platform | Status in v0.4 | Notes |
| --- | --- | --- |
| Windows 10/11 | Portable x64 | Primary target. Primary display only. The release tests exercise the panel and offline demo. Hardware and paid provider availability vary. |
| macOS | Python demo in CI | Needs Accessibility and Screen Recording permissions. |
| Linux | Python demo in CI | X11 expected; Wayland input and capture can be restricted. |

The control desk needs Tkinter (included with the standard Windows and macOS Python installers and
with most desktop Linux Python packages). Voice goals additionally need a microphone and the
`voice` extra. The Windows smoke test runs the desk off screen with hotkeys and tray integration disabled.

Python 3.11, 3.12, and 3.13 are supported. The test suite never moves the mouse or keyboard; it uses
a simulated backend and a fake capture.

## Limits and roadmap

**Known limits**

- The desktop backend captures the primary display. Screen images may include sensitive text.
- Background mode requires UI Automation support in the target Windows app.
- Audio features require suitable devices, service credentials and models. The packaged runtime includes the client libraries.
- Model configures the vision planner for this session. Options accepts a separate OpenAI voice key. CLI configuration is independent.
- No replay engine. The report is for inspection, not deterministic re-execution.
- The emergency stop is cooperative: an in-flight model request must return before Lowgear stops.
  A decline ends the run rather than asking for an alternative step.
- No MCP server yet.

**Roadmap**

- [x] Realtime streaming session: live screen frames and audio to a realtime model
- [x] Background mode (accessibility elements, no pointer takeover) and guide mode (annotations only)
- [x] System tray integration and global push-to-talk key
- [x] MCP server so other agents can request a Lowgear plan or run
- [ ] Policy files with allow/confirm/deny rules
- [ ] Deterministic replay from a trace and step-level diffing
- [ ] Multi-monitor capture with explicit display selection
- [ ] macOS and Linux validation, with permission checks in `doctor`
- [ ] Optional accessibility-tree observation alongside screenshots

Have a different priority? Open an issue with the task you are trying to do.

## FAQ

**Does it need an OpenAI account?**
No. Any endpoint that accepts OpenAI-style chat completions with image content works, including
local Ollama, LM Studio, or vLLM. `lowgear demo` needs no model at all.

**Can it run unattended?**
`--live --confirm none` will execute without prompts, with the step and size limits still applied.
That is not recommended on a machine you care about. Lowgear is not sandboxed and cannot promise
that a plausible-looking click is harmless.

**How do I use speech?**
Choose Speak goal for one transcription, or Live voice for realtime or turn-taking sessions. The
[voice guide](docs/live.md) explains the separate providers, model requirements and privacy tradeoffs.

**Does it record my screen?**
Only if you ask. Screenshots exist in memory and are sent to the model endpoint you configured.
They are written to disk only with `--save-screenshots`. Typed text is redacted in traces by
default; use `--record-text` to keep it.

**Is it a sandbox?**
No. `lowgear demo` uses a simulated desktop, but `lowgear run --live` controls your real mouse and
keyboard. See [docs/safety.md](docs/safety.md).

## Contributing

Issues and pull requests are welcome. The most useful contributions are small, testable changes:
a provider adapter, a policy rule, a bug report with a trace (redacted), or a clearer failure
message. Read [CONTRIBUTING.md](CONTRIBUTING.md) first; keep tests free of real mouse and keyboard
input. Security reports should follow [SECURITY.md](SECURITY.md), not the public issue tracker.

If Lowgear is useful to you, a star helps other people find it. If you build something on top of
it, open a discussion or an issue and share what you learned.

## License

[MIT](LICENSE) © 2026 Yao Yuhao. Lowgear is an independent implementation; it does not include code
from OpenAI Skydive, Freefall, or other desktop agents.
