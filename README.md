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

<p align="center">
  <img src="assets/loop.svg" alt="The Lowgear loop: observe, plan, gate, act, record, then take a fresh screenshot." width="900">
</p>

Lowgear is a small, readable desktop agent for Windows. Give it a goal, connect any vision-capable
OpenAI-compatible model, and it works through the task **one action at a time**: look at a fresh
screenshot, propose a single click or keystroke, wait for your approval, carry it out, and write
down what happened.

It is built for the opposite of a speed race. There is no live video stream, no hidden daemon, and
no telemetry. A run is a dry run unless you pass `--live`, every live action is confirmed by default,
and each step ends up in a local trace and a shareable HTML report.

> **v0.1 scope.** Lowgear is a CLI, not a sandbox. It is validated on Windows 10/11, drives the
> primary display, and talks to models over the OpenAI-compatible `/chat/completions` API. Read
> [Safety](docs/safety.md) before giving it a live goal.

## Try it in 30 seconds

Requires Python 3.11+ and Windows 10/11. No API key is needed for the demo.

```bash
pipx install "git+https://github.com/Luminousyyh/lowgear.git"
lowgear demo
lowgear doctor
```

`lowgear demo` runs a deterministic note-taking scenario in a **simulated desktop**. It uses no
network and never moves your real mouse or types on your keyboard. It writes a trace, annotated
screenshots, and a self-contained report under `runs/`. Open the printed `report.html` in a browser.

Prefer a virtual environment?

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install "git+https://github.com/Luminousyyh/lowgear.git"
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
interactive terminal declines the step and ends the run.

<details>
<summary>What a run looks like</summary>

```text
lowgear 0.1.0 · live · model your-vision-model · backend desktop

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

- **Dry run by default.** `lowgear run` without `--live` proposes one step and executes nothing.
- **Approval before action.** Live mode defaults to `--confirm all`. `--confirm risky` auto-approves
  plain clicks, scrolling, and waits, but asks before typing, dragging, right-clicking, or shortcuts
  with a modifier. `--confirm none` must be requested explicitly.
- **Hard refusals stay on.** `ctrl+alt+delete` is refused in every mode, and an action can never
  leave the observed screenshot bounds.
- **Bounded runs.** 15 steps by default (hard maximum 50), waits capped at 5 seconds, typed text
  capped at 2,000 characters. `Ctrl+C` stops the next step.
- **Local, opt-in records.** Traces stay in `runs/`. Screenshots are not saved unless you pass
  `--save-screenshots`; typed text is redacted unless you pass `--record-text`. There is no
  telemetry.
- **Keys stay out of arguments.** The API key is read only from `LOWGEAR_API_KEY`, never from a
  CLI flag, and is removed from provider error messages.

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
- **Traces you can read.** JSONL events plus a self-contained HTML report with annotated
  screenshots, policy decisions, confirmations, and results.
- **A small core.** Standard library CLI and HTTP, Pillow for pixels, PyAutoGUI for input, and
  `pyperclip` for Unicode typing. Every module is meant to be read in one sitting.

## Install

**pipx (recommended for the CLI):**

```bash
pipx install "git+https://github.com/Luminousyyh/lowgear.git"
```

**pip in a virtual environment:**

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install "git+https://github.com/Luminousyyh/lowgear.git"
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

Lowgear is not on PyPI. GitHub Releases include built wheel and source archives.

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
lowgear run GOAL [--live] [--confirm all|risky|none] [--model NAME] [--base-url URL]
                 [--max-steps N] [--max-width PX] [--out DIR]
                 [--save-screenshots] [--record-text]
lowgear demo [--out DIR]
lowgear report RUN_DIR [--open]
lowgear doctor
```

| Command | What it does |
| --- | --- |
| `lowgear demo` | Runs the offline simulated desktop. No network, no API key, no real input. |
| `lowgear run GOAL` | Dry run: observe, ask the model for step one, print the proposal. |
| `lowgear run GOAL --live` | Execute after approval according to `--confirm`. |
| `lowgear report RUN_DIR` | Rebuild `report.html` from `trace.jsonl`. |
| `lowgear doctor` | Check Python, Pillow, PyAutoGUI, pyperclip, screen capture, model env, and the run directory. It never sends input. |

Useful variations:

```bash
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

- **Sent to your model endpoint, every step:** the annotated screenshot, your goal, the step
  number, cursor position, and a short summary of the last up-to-four action results.
- **Never sent:** clipboard contents, files, environment variables, API keys (the key is only sent
  as the `Authorization` header to your configured endpoint), or any telemetry.
- **Stored locally in `runs/`:** trace events, and only with opt-in flags, annotated screenshots
  and typed text. The report is a single HTML file with no external network requests.

Lowgear has no password-field detection. If a password manager, banking page, or private document
is visible, it can be in the next screenshot. Use dry runs, a local model, or keep those windows
out of the task.

## Where it fits

| | OpenAI Skydive | Freefall | Lowgear |
| --- | --- | --- | --- |
| Shape | Hosted desktop agent in ChatGPT | Open-source macOS voice + screen app | Open-source Windows-first CLI |
| Interaction | Continuous screen and voice | Streaming screen, voice, menu-bar app | One screenshot, one action, one approval |
| Models | OpenAI | Many providers and local models | Any OpenAI-compatible vision endpoint |
| Best for | Hands-free speed on macOS | A polished macOS desktop companion | Auditable, step-by-step automation and experimentation |

Freefall is a strong choice if you want a native macOS voice agent today. Lowgear explores the
slower end of the same idea: a small loop you can read, test, and approve at every step. Facts about
other projects change; check their repositories for current details.

## Platform support

| Platform | Status in v0.1 | Notes |
| --- | --- | --- |
| Windows 10/11 | Validated | Primary target. Primary display only. |
| macOS | Code path present, not validated | Needs Accessibility and Screen Recording permissions. |
| Linux | Code path present, not validated | X11 expected; Wayland input and capture can be restricted. |

Python 3.11, 3.12, and 3.13 are supported. The test suite never moves the mouse or keyboard; it uses
a simulated backend and a fake capture.

## Limits and roadmap

**Known limits in v0.1**

- Primary display only; no multi-monitor support.
- No voice, no continuous streaming, no background mode, no tray app.
- No password-field awareness or secure-input exclusion.
- One built-in planner format (OpenAI-compatible vision chat), no native Anthropic or Gemini APIs
  (use an OpenAI-compatible gateway if needed).
- No replay engine. The report is for inspection, not deterministic re-execution.
- The confirmation prompt needs a terminal; a decline ends the run rather than asking for an
  alternative step.

**Roadmap**

- [ ] Global emergency hotkey and a small tray/pause control
- [ ] Policy files with allow/confirm/deny rules
- [ ] Deterministic replay from a trace and step-level diffing
- [ ] Multi-monitor capture with explicit display selection
- [ ] macOS and Linux validation, with permission checks in `doctor`
- [ ] Optional accessibility-tree observation alongside screenshots
- [ ] More provider and backend examples

Have a different priority? Open an issue with the task you are trying to do.

## FAQ

**Does it need an OpenAI account?**
No. Any endpoint that accepts OpenAI-style chat completions with image content works, including
local Ollama, LM Studio, or vLLM. `lowgear demo` needs no model at all.

**Can it run unattended?**
`--live --confirm none` will execute without prompts, with the step and size limits still applied.
That is not recommended on a machine you care about. Lowgear is not sandboxed and cannot promise
that a plausible-looking click is harmless.

**Why not stream video like Skydive or Freefall?**
Streaming is faster and harder to audit. Lowgear takes a fresh screenshot after each confirmed
action, which keeps each decision inspectable, easy to log, and cheap for local models.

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
