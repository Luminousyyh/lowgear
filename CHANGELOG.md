# Changelog

All notable changes to Lowgear are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions use
[Semantic Versioning](https://semver.org/).

## [0.2.0] - 2026-12-17

Adds the native control desk, spoken goals, and a global emergency stop on top of the same safe
single-step loop.

### Added

- **Control desk (`lowgear app`).** A Tkinter window with a live in-memory view of the model's
  annotated screenshot, in-window Approve & act / Decline, a dedicated STOP, a run log, a report
  launcher, confirm-mode selector, and an optional Speak goal button. It runs the same loop,
  policy, trace, and report as the CLI.
- **Global emergency stop.** In live CLI runs and while the control desk is open, double-tapping
  Esc anywhere sets a cooperative stop flag; the loop checks it before capture, before planning,
  after planning, and before execution, and wakes pending confirmations as "no". `--no-hotkey`
  disables the listener. Backed by `pynput` through a pure, unit-tested detector.
- **Voice goals (`--voice`, Speak goal).** Optional `voice` extra records a short WAV with
  `sounddevice` and sends it to an OpenAI-compatible `/audio/transcriptions` endpoint using the
  existing base URL and API key. `LOWGEAR_STT_MODEL` / `--stt-model` select the model. Audio is
  not stored in traces. The control desk records a 5-second clip.
- `run_task()` gained `on_observation` (isolated in-memory preview callback) and `stop_requested`
  (cooperative stop), both covered by tests.
- `doctor` now checks Tkinter, the hotkey dependency, the optional voice dependencies, and the
  speech-to-text model variable.
- Control desk screenshot in `assets/control-desk.png`, plus updated English and Chinese READMEs,
  architecture, safety, and provider guides.

### Fixed

- A cooperative stop now records a `run_end` event with status `interrupted` (previously only
  `KeyboardInterrupt` wrote the final event).
- Provider response parsing now treats a malformed `message` field as a clean provider error.

### Known limits

- No continuous realtime audio/video streaming to a model, no spoken replies, and no continuous
  conversation; voice input is one short clip per goal.
- No pointer-free background mode, guide-only overlay, MCP server, or tray integration yet.
- The emergency stop is cooperative: an in-flight model request can delay it until it returns.
- Windows 10/11 remains the validated platform; the control desk needs Tkinter.

## [0.1.0] - 2026-12-17

First public pre-release. Windows-first CLI, no PyPI package.

### Added

- One-action-at-a-time loop: capture the primary display, plan with a vision model, validate, gate,
  execute, record, and take a fresh screenshot.
- OpenAI-compatible provider (`POST {base_url}/chat/completions` with `image_url` input), configured
  by `LOWGEAR_MODEL`, `LOWGEAR_BASE_URL`, and `LOWGEAR_API_KEY`. One automatic correction retry for
  invalid replies; no vendor SDK.
- Desktop backend using Pillow `ImageGrab` for capture, PyAutoGUI for mouse and keyboard, and
  clipboard paste with restoration for Unicode text.
- Action vocabulary: `click`, `double_click`, `right_click`, `drag`, `scroll`, `type`, `key`,
  `wait`, `finish`, validated with strict fields, ranges, key names, and screenshot bounds.
- Safety controls: dry run by default, `--live` opt-in, `all` / `risky` / `none` confirmation
  modes, fail-closed prompts, bounded steps and input sizes, and a hard refusal of
  `ctrl+alt+delete`.
- Local JSONL traces with typed-text redaction by default, opt-in screenshot storage and typed-text
  recording, and an opt-in `--save-screenshots` / `--record-text` pair.
- Self-contained HTML report with annotated screenshots, timeline navigation, policy and
  confirmation status, and a summary; no external network requests.
- `lowgear demo`: offline simulated note-taking desktop with generated screenshots and report; no
  network and no real input.
- `lowgear doctor`: dependency, display, endpoint, and run-directory checks without sending input.
- `lowgear report RUN_DIR [--open]` to rebuild a report from a trace.
- Documentation: English and Chinese READMEs, architecture, safety, provider, and extension guides,
  contributing guide, security policy, code of conduct, and citation metadata.
- Project homepage in `site/` deployed to GitHub Pages, plus a GitHub Actions CI matrix.

### Security

- API keys are read only from the environment and redacted from provider error messages.
- Report data escapes `<` in embedded JSON and builds DOM nodes with `textContent`; screenshot
  paths are confined to the run directory.

### Known limits

- Windows 10/11 is the validated platform; macOS and Linux code paths are untested.
- Primary display only; no multi-monitor, voice, streaming, tray app, or background mode.
- No password-field detection, sandboxing, replay engine, or native Anthropic/Gemini adapters.

[0.2.0]: https://github.com/Luminousyyh/lowgear/releases/tag/v0.2.0
[0.1.0]: https://github.com/Luminousyyh/lowgear/releases/tag/v0.1.0
