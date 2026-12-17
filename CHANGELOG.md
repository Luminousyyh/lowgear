# Changelog

All notable changes to Lowgear are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions use
[Semantic Versioning](https://semver.org/).

## [0.6.0] - 2026-12-17

- Select a private window or an explicit pair. Use Windows UI Automation and an independent, click-through target pointer.
- In Agent cursor and Drive tasks the Windows panel pauses on physical input outside Lowgear. Resume with a fresh observation.
- Choose local Vosk speech in English or Chinese, interim transcription and system speech replies. The optional GGUF planner uses selected controls without taking screenshots.
- Verify field writes by reading back the destination. Includes a reproducible cross-application voice test using WinForms and WPF.
- The Windows ZIP includes inference engines. Model files are separate, user-initiated downloads with integrity checks.

## [0.5.0] - 2026-12-17

### Added
- A draggable English and Chinese popover with one input for goals and corrections, a countdown before sharing, four modes, live step previews, approvals and an offline walkthrough.
- Ctrl+Shift+Space opens the panel. Hold Ctrl+Alt+Space to dictate. Live voice supports text updates and microphone mute.
- Session preferences, three action speeds and pause with replanning for ordinary live tasks.
- Windows foreground checks for keyboard input and checks for pointer actions aimed at Lowgear.

### Fixed
- Discard outstanding proposals after a correction or pause, including during confirmation.
- Use the Realtime GA audio schema, handle speech during approval and isolate OpenAI voice keys from custom Realtime hosts.
- Double Esc also cancels the countdown and closes pending Guide instructions.
- Hide background set_value payloads in action records by default.

## [0.4.0] - 2026-12-17

### Added
- A portable Windows x64 ZIP with the desktop, CLI, runtime and optional dependencies.
- Offline demo in the control desk, with simulated frames, STOP and a local HTML report.
- Session-only vision model setup, local server presets and an optional test using a generated image.
- A Windows job that unpacks the archive and checks both programs without Python on PATH.
- macOS coverage for the Python tests and offline demo.

### Fixed
- Tray callbacks now dispatch the selected menu action.
- Desktop reports go to a user-owned folder even if the application directory is read-only.

## [0.3.0] - 2026-12-17

"Live Desk": complete the desktop-agent surface with modes, realtime voice, MCP, accounts, and tray.

### Added
- **Modes** `dry-run`, `drive`, `background`, `guide` (`--mode`; `--live` = drive). Background uses Windows UI Automation (`invoke`, `set_value`, `toggle`, `select`, `focus`) with password fields never read/filled; guide draws click-through annotations with Next/Stop and never sends input.
- **Realtime live voice** (`lowgear live --engine realtime`): OpenAI Realtime WebSocket with PCM16 audio in/out, server VAD, screen-frame `input_image` updates, `computer_action`/`look` tools, barge-in, policy and confirmation per action.
- **Fallback voice conversation** (`--engine fallback`): VAD recording -> STT -> existing loop -> TTS summary, looped.
- **TTS** (`tts.py`): system speech (SAPI/`say`/`espeak`/`spd-say`) and OpenAI-compatible `/audio/speech`; `run --speak`, live sessions, `Speaker.stop()`.
- **Providers/auth**: registry (`deepseek:`, `openai:`, `openrouter:`, `ollama:`, `lmstudio:`, `vllm:`, `openai-compatible:`, `chatgpt:`, `openai-realtime:`); layered config; env or OS keyring keys; `lowgear models`, `lowgear auth set-key/clear/status/login codex`. Codex account reuse via official login and read-only `codex exec --json --image` (no token copying).
- **MCP server** (`lowgear mcp`): stdio JSON-RPC plus optional loopback HTTP bearer token; tools status, modes, observe, run_task, stop; live modes gated by `--allow-live`; single-run lock.
- **Tray and push-to-talk**: pystray menu (open/stop/guide/live/quit), hide-to-tray, configurable hold-to-talk combo (default `ctrl+alt+space`) feeding the control desk; desk adds mode/confirm/engine selectors and live voice.
- Docs: `docs/modes.md`, `docs/auth.md`, `docs/live.md`, `docs/mcp.md`; 102 tests covering fake UIA, realtime transport, MCP, tray/PTT.

### Verified locally
- DeepSeek test key: `/models` returned `deepseek-flash` and `deepseek-v4-pro`; text chat with `deepseek-flash` replied. No vision/STT/TTS/Realtime models were exposed, so those paths use local protocol fixtures.
- Real Codex CLI provider with the signed-in account returned a valid click action end-to-end.
- Real Windows UI Automation capture tested against a foreground window; background element execution covered by fake-UIA tests (Tk exposes little UIA).
- Realtime/TTS/fallback/MCP/tray/PTT covered by unit tests; real OpenAI Realtime audio requires a compatible key/model.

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

[0.6.0]: https://github.com/Luminousyyh/lowgear/releases/tag/v0.6.0
[0.5.0]: https://github.com/Luminousyyh/lowgear/releases/tag/v0.5.0
[0.4.0]: https://github.com/Luminousyyh/lowgear/releases/tag/v0.4.0
[0.3.0]: https://github.com/Luminousyyh/lowgear/releases/tag/v0.3.0
[0.2.0]: https://github.com/Luminousyyh/lowgear/releases/tag/v0.2.0
[0.1.0]: https://github.com/Luminousyyh/lowgear/releases/tag/v0.1.0
