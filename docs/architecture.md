# Architecture

Lowgear is a single-process loop with two swappable edges: a **provider** that turns an observation
into one proposed action, and a **backend** that observes the screen and carries actions out. The
loop, policy, trace, and report do not know which model or platform is on the other side.

The design goal is not to hide complexity in a framework. It is to keep every decision on a
short, readable path:

```text
goal + screenshot + recent results
        │
        ▼
   Provider.plan()  ──►  Action (validated)
                              │
                              ▼
                         Policy.check()
                              │
                   deny ──────┼────── allow
                    │         │         │
                    ▼         ▼         ▼
              record      confirm?    Backend.execute()
              refusal        │             │
                             ▼             ▼
                         approve? ──►  record result
                             │
                             ▼
                       stop or continue
```

## Modules

| Path | Responsibility |
| --- | --- |
| `src/lowgear/cli.py` | Argument parsing, terminal event printing, confirmation prompt, `run` / `demo` / `report` / `doctor`. |
| `src/lowgear/loop.py` | The bounded state machine. Owns run status, step counting, confirmation handling, and `RunResult`. |
| `src/lowgear/actions.py` | The action grammar: allowed kinds, fields, ranges, key normalization, JSON extraction, bounds checks. |
| `src/lowgear/observe.py` | Capture scaling, 100 px grid overlay, JPEG encoding, `Observation` construction. |
| `src/lowgear/prompt.py` | System prompt and the text half of each model request. Kept separate for review. |
| `src/lowgear/policy.py` | Confirmation modes (`all`, `risky`, `none`) and hard refusals. |
| `src/lowgear/providers/` | `Provider` contract, `OpenAICompatibleProvider`, and the deterministic `ScriptedProvider`. |
| `src/lowgear/backends/` | `Backend` contract, real `DesktopBackend`, and `SimulatedBackend` for the demo and tests. |
| `src/lowgear/trace.py` | Run directories, append-only JSONL events, typed-text redaction, optional screenshots. |
| `src/lowgear/report.py` | Converts a trace into a self-contained HTML report with inline data and no network requests. |
| `src/lowgear/doctor.py` | Read-mostly environment checks; never sends input. |
| `src/lowgear/demo.py` | The offline, deterministic note-taking scenario. |
| `src/lowgear/app.py` | Tkinter control desk: preview, in-window approval, STOP, voice goal, report launcher. Loaded only by `lowgear app`. |
| `src/lowgear/hotkeys.py` | Pure double-Esc detector plus the global `pynput` listener; disabled with `--no-hotkey`. |
| `src/lowgear/voice.py` | Optional microphone recording and multipart speech-to-text via `{base_url}/audio/transcriptions`. |

## One step, in order

`run_task()` in `loop.py` performs the same sequence for every step:

1. **Capture.** `build_observation()` asks the backend for a `Capture` (image, screen size, cursor).
   It scales the image to `max_width`, draws the grid, encodes JPEG, and keeps only the last four
   history lines.
2. **Observe event.** If screenshots are enabled, the annotated image is written to
   `shots/step-NNN.jpg` and the relative path goes into the trace. Otherwise only dimensions and
   cursor are recorded.
3. **Plan.** `provider.plan(observation)` returns an `Action`. It is validated again against the
   observed image size, so a scripted or buggy provider cannot bypass bounds checks.
4. **Gate.** `Policy.check(action)` returns `allow`, `confirm`, or `deny` with a reason. The
   action payload and policy result are logged before anything executes.
5. **Stop conditions.**
   - Dry run (`live=False`): the loop records `planned` and returns after the first proposal.
   - `deny`: the refusal is recorded as a failed result, the model sees it in history, and the
     loop continues (bounded by `max_steps`).
   - `confirm`: the CLI callback asks the person. "No", EOF, or a non-interactive stdin ends the
     run with status `declined`. The step is not executed. The control desk uses the same callback
     seam: the worker pauses on a `threading.Event`, the Tk main thread shows Approve / Decline,
     and the answer is handed back without sharing UI state.
6. **Stop checks.** `stop_requested` is consulted before capture, before planning, after planning,
   and before execution. A request from double-Esc or STOP wakes a pending confirmation with "no".
   If the stop was requested, the status is `interrupted`, not `declined`. Stopping is cooperative:
   an in-flight provider request is allowed to return before the loop exits.
7. **Act.** `finish` ends the run with the model's summary and never calls the backend.
   Every other action is passed to `backend.execute(action, geometry)`. Backend failures are
   recorded as failed results; they do not crash the run.
8. **Record.** A `result` event is appended and a compact line enters in-memory history for the
   next prompt. An optional `on_observation` callback receives the annotated frame for an
   in-memory preview (the control desk); it is isolated with `try/except` so a UI bug cannot break
   a run, and it never writes to disk. The next step starts from a fresh capture; no state is
   assumed.

When the loop exits, `run_end` is written with a status, step count, and summary. The report is
then rebuilt from `trace.jsonl`, so the trace is always the source of truth.

### Statuses and exit codes

| Status | Meaning | Exit code |
| --- | --- | --- |
| `finished` | Model returned `finish` and it was not blocked. | 0 |
| `planned` | Dry run completed after proposing one step. | 0 |
| `error` | Provider, capture, or action-validation error. | 1 |
| `declined` | A person declined a confirmation, or no interactive confirmation was available. | 2 |
| `max_steps` | Step limit reached without `finish`. | 3 |
| `interrupted` | `KeyboardInterrupt`, double-Esc, or STOP during observe, plan, confirm, or act. | 130 |

## Data contracts

### Action

`Action(kind, args, reason)` is immutable. `args` contains only fields from the schema in
`actions.py`; `validate_action()` normalizes key combos, applies defaults, caps `reason`, and
rejects unknown fields. Coordinates are integer pixels in the **observed**, possibly downscaled
image, never real screen pixels.

| Kind | Required fields | Optional | Notes |
| --- | --- | --- | --- |
| `click`, `double_click`, `right_click` | `x`, `y` | | Within observed image. |
| `drag` | `x1`, `y1`, `x2`, `y2` | | Left-button drag. |
| `scroll` | `x`, `y`, `direction` (`up`/`down`) | `amount` (1-10, default 3) | Scrolls at the pointer location. |
| `type` | `text` | | 1-2,000 characters; pasted via clipboard. |
| `key` | `keys` | | `+`-separated combo, e.g. `ctrl+s`; canonicalized. |
| `wait` | | `seconds` (0.1-5.0, default 0.5) | |
| `finish` | `summary` | | Ends the run; never sent to a backend. |

`reason` is optional, capped at 500 characters, and shown to the person at the approval gate.

### Geometry

`Geometry(screen_size, image_size).to_screen(x, y)` maps observation pixels to the real screen:

```text
sx = round(x * screen_width / image_width)
sy = round(y * screen_height / image_height)
```

The result is clamped to the screen edges. Keeping this object explicit makes simulated and real
backends testable with different observation sizes.

### Provider

```python
class Provider:
    def plan(self, observation: Observation) -> Action: ...
```

`Observation` carries the goal, step and max steps, the annotated image, JPEG bytes, real screen
size, cursor position, and recent history. A provider may use any transport; `OpenAICompatibleProvider`
uses `urllib` and accepts an injectable transport for tests.

### Backend

```python
class Backend:
    def capture(self) -> Capture: ...
    def execute(self, action: Action, geometry: Geometry) -> str: ...
```

`capture()` returns a PIL image, screen size, and optional cursor. `execute()` handles every action
except `finish`, raising `BackendError` on failure. The real backend converts PyAutoGUI's corner
fail-safe into a readable error; the simulated backend interprets clicks as hitboxes in its drawn
window.

## Observation details

- Only the primary display is captured.
- Scaling preserves aspect ratio; width is capped at `max_width` (default 1280).
- A 10×10 grid is drawn at 100 px intervals **after** scaling, with numeric labels. The prompt tells
  the model that coordinates are pixels in the image it receives.
- JPEG quality is 82 to keep local requests fast and small.

## Trace and report

`trace.jsonl` is append-only; each line is one JSON object with `type` and UTC `at`:

| Event | Key fields |
| --- | --- |
| `run_start` | version, goal, mode, confirm, max_steps, max_width, record_text, save_screenshots, provider, model, backend, platform, python |
| `observation` | step, image/screen dimensions, cursor, optional screenshot path |
| `action` | step, redacted action payload, policy `{decision, reason}` |
| `confirmation` | step, approved |
| `result` | step, ok, output |
| `error` | step (when available), message |
| `run_end` | status, steps, summary |

Redaction is applied at the trace boundary in `redact_action()`, not in the UI: typed text is
replaced with `text_redacted: true` and `text_length` unless `record_text` is enabled. The model's
`reason` is retained and could quote typed text; treat traces as sensitive if the task involved
sensitive material.

`report.py` embeds the trace and any saved screenshots as data URIs inside a single HTML file.
The browser code builds nodes with `textContent`; the embedded JSON escapes `<` so model output
cannot break out of its script element. Screenshot paths are confined to the run directory.

## Control desk and voice goals

The control desk (`lowgear app`) is a thin Tkinter shell around `run_task`, not a second agent:

- A worker thread performs one run and pushes trace events, annotated frames, and "asking"
  requests through a `queue.Queue`.
- The Tk main thread polls that queue with `root.after(70, ...)` and is the only code that touches
  widgets. Confirmations block the worker on a `threading.Event`; Approve, Decline, and STOP set
  it. Closing the window sets the stop flag and releases a pending confirmation.
- The preview uses the in-memory observation image (via `on_observation`). Screenshots still only
  reach disk with the normal opt-in flags; the desk does not enable them.
- The double-Esc listener runs on pynput's thread and only posts a `hotkey_stop` item to the same
  queue; the Tk thread calls `emergency_stop()`. The detector is a pure object with injectable
  timestamps so it is unit-tested without an OS hook.
- Voice goals are separate from planning: `capture_voice_goal()` records a mono 16 kHz WAV with
  `sounddevice`, then `transcribe_wav()` posts multipart form data to
  `{LOWGEAR_BASE_URL}/audio/transcriptions`. The transcript becomes the goal string; no audio is
  placed in the trace. `voice` is an optional extra, imported lazily.

## Extension points and non-goals

Extension points are intentionally narrow: implement `Provider` or `Backend`, or add a policy
mode, then wire it in the CLI. See [extending.md](extending.md).

Lowgear v0.1 does not include a plugin loader, asynchronous actions, multi-monitor geometry,
streaming observations, an accessibility-tree observer, a daemon, or deterministic replay. Those
are deliberate omissions, not hidden abstractions waiting to be enabled.
