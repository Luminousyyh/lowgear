# Extending Lowgear

Lowgear has two extension seams: a **provider** proposes actions, and a **backend** observes and
acts. Both are small abstract classes. Add an implementation, wire it into the CLI, and add tests
that never touch real input.

## Add a provider

A provider receives an `Observation` and returns one `Action`. It should raise `ProviderError`
for anything the person can act on (bad credentials, unreachable endpoint, unusable reply) and
`ActionError` while parsing, or let `parse_action()` raise it.

```python
# src/lowgear/providers/example.py
from __future__ import annotations

from collections.abc import Callable

from ..actions import Action, parse_action
from ..errors import ProviderError
from ..observe import Observation
from .base import Provider


class ExampleProvider(Provider):
    name = "example"

    def __init__(self, *, model: str, decide: Callable[[Observation], str]) -> None:
        self.model = model
        self._decide = decide

    def plan(self, observation: Observation) -> Action:
        try:
            raw = self._decide(observation)
        except Exception as exc:
            raise ProviderError(f"Example provider failed: {exc}") from exc
        try:
            return parse_action(raw, image_size=observation.image_size)
        except Exception as exc:
            raise ProviderError(f"Example provider returned an unusable action: {exc}") from exc
```

Checklist:

- Read credentials from the environment, never from a CLI flag, and do not include them in
  `__repr__`, logs, or error messages. `OpenAICompatibleProvider._redact_secret()` shows one way.
- Keep the one-action-per-turn contract. Do not execute a tool or a second action inside `plan()`.
- Treat the screenshot and any text from it as untrusted. Keep the rules in `prompt.py` (or an
  equivalent) explicit and reviewable.
- Validate the reply with `parse_action(..., image_size=observation.image_size)` so coordinates
  cannot leave the observed image.
- Accept an injectable transport or callable, as `OpenAICompatibleProvider(transport=...)` does, so
  tests run offline.
- Add a section to [providers.md](providers.md) and a row in the README provider table if the
  provider needs configuration.
- If the provider needs a new optional dependency, put it behind an extra in `pyproject.toml` and
  import it lazily so `lowgear demo` still works without it.

### Wire it in

`cli.py::_cmd_run` currently constructs `OpenAICompatibleProvider.from_env(...)`. Add a flag or
environment switch there, pass the provider into `run_task()`, and set a useful `name` and `model`
string for the trace. Do not put provider-specific branches in `loop.py`.

### Test it

Use an `Observation` built with `tests.fakes.FakeBackend` and a fake transport that returns canned
bytes. Cover at least: a valid action, one invalid reply followed by a correction, two invalid
replies, an HTTP error, and an unreachable endpoint. `tests/test_providers.py` is the model.

## Add a backend

A backend returns a `Capture` and applies actions. The loop relies on two guarantees:

1. `capture()` returns a PIL image, the real screen size, and (when available) the cursor position.
2. `execute()` either performs the action and returns a short human-readable result, or raises
   `BackendError` without leaving the caller to guess whether it partially succeeded.

```python
# src/lowgear/backends/example.py
from __future__ import annotations

from PIL import Image

from ..actions import Action
from ..errors import BackendError
from .base import Backend, Capture, Geometry


class ExampleBackend(Backend):
    name = "example"

    def capture(self) -> Capture:
        image = Image.new("RGB", (1280, 800), "white")
        return Capture(image=image, screen_size=image.size, cursor=None)

    def execute(self, action: Action, geometry: Geometry) -> str:
        if action.kind == "click":
            x, y = geometry.to_screen(action.args["x"], action.args["y"])
            # send the click through your platform layer here
            return f"Clicked at ({x}, {y})."
        raise BackendError(f"ExampleBackend does not implement {action.kind!r}.")
```

Checklist:

- Accept screenshot-pixel coordinates and convert them with `Geometry.to_screen()`. Never assume
  the observation and the real screen are the same size.
- Import platform or GUI libraries lazily inside methods. Headless CI, `lowgear demo`, and
  `lowgear --help` must not need a display or an input library at import time.
- Translate library-specific exceptions into `BackendError` with a next step the person can take.
- Do not call `finish`; the loop handles it without touching the backend.
- Preserve the clipboard around pasted text, or use a platform API that does not need it.
- Keep `name` short and stable; it is recorded in `run_start`.

### Wire it in

`cli.py::_cmd_run` calls `load_desktop_backend()`. Add a backend selector there and pass it to
`run_task()`. A backend that only observes (read-only mode) can still use the loop: raise
`BackendError` from `execute()` for every non-finish action.

### Test it

Use `Geometry(screen_size=(1280, 800), image_size=(640, 400))` and assert that clicks land at the
expected real coordinates. Do not call real input APIs in tests. `SimulatedBackend` shows how to
make a deterministic environment with hitboxes and state; `tests/test_simulated.py` covers it.

## Change the action vocabulary

Adding or changing an action touches more than one file. Use this checklist:

1. `actions.py`: add the kind to `ACTION_KINDS` and `_SCHEMA`, validate ranges, decide defaults,
   and teach `brief()` how to summarize it.
2. `prompt.py`: document the JSON shape and any rule about when to use it.
3. `policy.py`: decide whether the action is risky by default and whether any hard refusal applies.
4. `backends/desktop.py` and `backends/simulated.py`: implement the action or return a clear error.
5. `report.py`: `actionTitle()` and `VERBS` in the embedded script need a readable label.
6. Tests: add valid and invalid cases to `test_actions.py`, policy cases, backend behavior, and a
   report case if the display is non-trivial.
7. Docs: update the action table in [architecture.md](architecture.md) and the examples in both
   READMEs.

## Change policy

`Policy` is intentionally a small function of `(mode, action)` rather than a rules engine. To add
a rule, add it to `Policy.check()` with a reason that names the rule, update the table in
[architecture.md](architecture.md) and [safety.md](safety.md), and add tests for `all`, `risky`, and
`none` modes plus a hard-refusal case. A configurable policy file is on the roadmap; avoid adding
one-off flags before that design exists.

## Change the trace format

`trace.jsonl` is the source of truth for reports. If you add an event or field:

- Keep events append-only and JSON-serializable; never write non-finite numbers.
- Apply redaction before `trace.log()`, not in the report.
- Update `build_report_data()` and the report script, and test that model-controlled strings are
  inserted with `textContent`, never `innerHTML`.
- Older traces should keep rendering: missing optional fields must not break the report.

## Development workflow

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
pytest
lowgear demo --out runs
```

Keep pull requests focused. A provider, a backend, a policy change, or a bug fix with its test is
the right size. If you are unsure where something belongs, open an issue or discussion with the
goal and the smallest trace that shows the problem.
