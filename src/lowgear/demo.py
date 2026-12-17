"""An offline, deterministic run against the simulated desktop."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from .backends.simulated import SimulatedBackend
from .loop import RunResult, run_task
from .observe import Observation
from .providers.scripted import ScriptedProvider

DEMO_GOAL = "Create a short note in the demo desktop and save it."
DEMO_SUMMARY = "Created and saved a short note in the simulated desktop."
DEMO_TEXT = "Oat milk, coffee, and a quieter inbox."


def demo_script() -> list[dict[str, Any]]:
    return [
        {"action": "click", "x": 232, "y": 212, "reason": "Open a fresh note."},
        {"action": "type", "text": DEMO_TEXT, "reason": "Write the short note."},
        {"action": "click", "x": 1074, "y": 688, "reason": "Save the note."},
        {"action": "finish", "summary": DEMO_SUMMARY, "reason": "The note is saved."},
    ]


def run_demo(
    out_dir: str | Path = "runs",
    on_event: Callable[[dict[str, Any]], None] | None = None,
    *,
    on_observation: Callable[[Observation], None] | None = None,
    stop_requested: Callable[[], bool] | None = None,
) -> RunResult:
    """Run the built-in demo. No network, API key, or real input is used."""
    backend = SimulatedBackend()
    provider = ScriptedProvider(demo_script())
    result = run_task(
        goal=DEMO_GOAL,
        backend=backend,
        provider=provider,
        model="scripted-demo",
        live=True,
        confirm_mode="none",
        max_steps=8,
        max_width=1280,
        save_screenshots=True,
        record_text=True,
        out_dir=out_dir,
        confirm=None,
        on_event=on_event,
        on_observation=on_observation,
        stop_requested=stop_requested,
    )
    if result.status == "interrupted":
        return result
    if result.status != "finished" or not backend.state.get("saved"):
        raise RuntimeError(f"The built-in demo did not finish as expected (status: {result.status}).")
    return result
