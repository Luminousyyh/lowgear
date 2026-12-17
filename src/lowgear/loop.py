"""The bounded observe → plan → gate → act → record loop."""

from __future__ import annotations

import platform
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from . import __version__
from .actions import Action, validate_action
from .backends.base import Backend, Geometry
from .errors import ActionError, BackendError, ProviderError
from .observe import Observation, build_observation
from .policy import Decision, Policy
from .providers.base import Provider
from .report import write_report
from .session import SessionControls
from .trace import RunTrace, make_run_dir, redact_action

MAX_STEPS_LIMIT = 50
CONFIRM = Callable[[Action, str], bool]
EventObserver = Callable[[dict[str, Any]], None]

_EXIT_CODES = {
    "finished": 0,
    "planned": 0,
    "error": 1,
    "declined": 2,
    "max_steps": 3,
    "interrupted": 130,
}


@dataclass(frozen=True)
class RunResult:
    status: str
    steps: int
    summary: str
    run_dir: Path
    report_path: Path | None

    @property
    def exit_code(self) -> int:
        return _EXIT_CODES.get(self.status, 1)


def _history_line(step: int, action: Action, output: str) -> str:
    text = f"{step}. {action.brief()} -> {output}"
    return text if len(text) <= 320 else text[:317] + "..."


def run_task(
    *,
    goal: str,
    backend: Backend,
    provider: Provider,
    model: str,
    live: bool = False,
    confirm_mode: str = "all",
    run_mode: str = "drive",
    max_steps: int = 15,
    max_width: int = 1280,
    save_screenshots: bool = False,
    record_text: bool = False,
    out_dir: str | Path = "runs",
    confirm: CONFIRM | None = None,
    on_event: EventObserver | None = None,
    on_observation: Callable[[Observation], None] | None = None,
    stop_requested: Callable[[], bool] | None = None,
    controls: SessionControls | None = None,
) -> RunResult:
    """Run one goal. Without ``live`` it only observes and proposes one step.

    ``stop_requested`` is checked at step boundaries and after planning; it is a
    cooperative stop, so an in-flight model request is allowed to finish first.
    """
    if not 1 <= max_steps <= MAX_STEPS_LIMIT:
        raise ValueError(f"max_steps must be between 1 and {MAX_STEPS_LIMIT}.")
    if not goal.strip():
        raise ValueError("goal must not be empty.")
    policy = Policy(confirm_mode, run_mode=run_mode)

    run_dir = make_run_dir(out_dir, goal)
    trace = RunTrace(run_dir, record_text=record_text, save_screenshots=save_screenshots)

    def emit(event: dict[str, Any]) -> None:
        if on_event is not None:
            on_event(event)

    def should_stop() -> bool:
        return bool(stop_requested and stop_requested())

    def finish_trace(status: str, steps: int, summary: str) -> None:
        emit(trace.log("run_end", status=status, steps=steps, summary=summary))

    history: list[str] = []
    steps_done = 0
    status: str | None = None
    summary = ""
    end_logged = False

    with trace:
        emit(
            trace.start(
                version=__version__,
                goal=goal,
                mode="live" if live else "dry-run",
                run_mode=run_mode,
                confirm=confirm_mode,
                max_steps=max_steps,
                max_width=max_width,
                record_text=record_text,
                save_screenshots=save_screenshots,
                provider=getattr(provider, "name", provider.__class__.__name__),
                model=model,
                backend=getattr(backend, "name", backend.__class__.__name__),
                platform=platform.platform(),
                python=platform.python_version(),
            )
        )
        try:
            for step in range(1, max_steps + 1):
                if controls:
                    import time

                    while (controls.paused.is_set() or controls.speaking.is_set()) and not should_stop():
                        time.sleep(.05)
                    revision, task = controls.snapshot(goal)
                    controls.proposal = revision
                else:
                    task = goal

                def superseded():
                    if controls and not controls.current(revision):
                        emit(trace.log("superseded", step=step))
                        return True
                    return False

                if should_stop():
                    status = "interrupted"
                    summary = "Stopped at your request before the next step."
                    break
                try:
                    observation = build_observation(
                        backend, task, step, max_steps, history, max_width=max_width
                    )
                except BackendError as exc:
                    status, summary = "error", str(exc)
                    emit(trace.log("error", step=step, message=summary))
                    break

                screenshot = (
                    trace.save_screenshot(step, observation.image) if save_screenshots else None
                )
                emit(
                    trace.log(
                        "observation",
                        step=step,
                        image_width=observation.image_size[0],
                        image_height=observation.image_size[1],
                        screen_width=observation.screen_size[0],
                        screen_height=observation.screen_size[1],
                        cursor=list(observation.cursor) if observation.cursor else None,
                        screenshot=screenshot,
                        view_chars=len(observation.view),
                    )
                )
                if on_observation is not None:
                    try:
                        on_observation(observation)
                    except Exception:
                        pass  # a preview callback must never break a run

                if should_stop():
                    status = "interrupted"
                    summary = "Stopped at your request before asking the model."
                    break

                if superseded():
                    continue
                try:
                    proposed = provider.plan(observation)
                    action = validate_action(proposed, image_size=observation.image_size)
                except ProviderError as exc:
                    status, summary = "error", str(exc)
                    emit(trace.log("error", step=step, message=summary))
                    break
                except ActionError as exc:
                    status, summary = "error", f"Invalid action from the planner: {exc}"
                    emit(trace.log("error", step=step, message=summary))
                    break

                if should_stop():
                    status = "interrupted"
                    summary = "Stopped at your request before using the proposed action."
                    break

                if superseded():
                    continue
                policy_result = policy.check(action)
                if policy_result.decision is not Decision.DENY and hasattr(backend, "target_for"):
                    point = backend.target_for(action)
                    if point:
                        emit({"type":"target", "point":point, "label":backend.target_label(action)})
                emit(
                    trace.log(
                        "action",
                        step=step,
                        action=redact_action(action, record_text=record_text),
                        policy=policy_result.to_dict(),
                    )
                )

                if not live:
                    status = "planned"
                    steps_done = 1
                    if action.kind == "finish" and action.args.get("summary"):
                        summary = action.args["summary"]
                    elif action.kind in {"type", "set_value"} and not record_text:
                        summary = f"Dry run: proposed {action.kind} (text hidden). Nothing was executed."
                    else:
                        summary = f"Dry run: proposed {action.brief()}. Nothing was executed."
                    break

                if policy_result.decision is Decision.DENY:
                    output = f"Blocked by policy: {policy_result.reason}"
                    emit(trace.log("result", step=step, ok=False, output=output))
                    history.append(_history_line(step, action, output))
                    steps_done = step
                    continue

                if policy_result.decision is Decision.CONFIRM:
                    approved = False
                    if confirm is not None:
                        approved = bool(confirm(action, policy_result.reason))
                    emit(trace.log("confirmation", step=step, approved=approved))
                    if not should_stop() and superseded():
                        continue
                    if not approved:
                        output = "Declined by the person; no input was sent."
                        emit(trace.log("result", step=step, ok=False, output=output))
                        steps_done = step - 1
                        if should_stop():
                            status = "interrupted"
                            summary = "Stopped at your request before executing the step."
                        else:
                            status = "declined"
                            summary = "Stopped because the next step was not approved."
                        break

                if controls and action.kind != "finish":
                    controls.wait(revision, should_stop)
                if should_stop():
                    status = "interrupted"
                    summary = "Stopped at your request before executing the step."
                    steps_done = step - 1
                    break
                if superseded():
                    continue

                if action.kind == "finish":
                    summary = action.args.get("summary") or "Finished."
                    steps_done = step
                    emit(trace.log("result", step=step, ok=True, output=f"Finished: {summary}"))
                    status = "finished"
                    break

                try:
                    output = backend.execute(
                        action, Geometry(observation.screen_size, observation.image_size)
                    )
                    ok = True
                except BackendError as exc:
                    output = str(exc)
                    ok = False
                emit(trace.log("result", step=step, ok=ok, output=output))
                history.append(_history_line(step, action, output))
                steps_done = step

            if status is None:
                status = "max_steps"
                summary = f"Stopped after {max_steps} steps before the goal was finished."
                steps_done = max_steps
        except KeyboardInterrupt:
            status = "interrupted"
            summary = "Interrupted by the user; no further actions will be proposed."
            finish_trace(status, steps_done, summary)
            end_logged = True

        if not end_logged:
            finish_trace(status, steps_done, summary)

    report_path = write_report(run_dir)
    return RunResult(
        status=status,
        steps=steps_done,
        summary=summary,
        run_dir=run_dir,
        report_path=report_path,
    )
