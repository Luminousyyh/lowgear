"""Append-only JSONL traces and the small redaction rules that protect them."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from PIL import Image

from .actions import Action
from .errors import TraceError


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def slugify(goal: str, limit: int = 32) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", goal.lower()).strip("-")
    return slug[:limit].strip("-") or "run"


def make_run_dir(out_dir: str | Path, goal: str) -> Path:
    root = Path(out_dir)
    root.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    base = f"{stamp}-{slugify(goal)}"
    candidate = root / base
    counter = 2
    while candidate.exists():
        candidate = root / f"{base}-{counter}"
        counter += 1
    candidate.mkdir(parents=True)
    return candidate


def redact_action(action: Action, *, record_text: bool = False) -> dict[str, Any]:
    """Return a trace-safe action payload. Typed text is hidden by default."""
    data = action.to_dict()
    if action.kind in {"type", "set_value"} and not record_text:
        text = data.pop("text", "")
        data["text_redacted"] = True
        data["text_length"] = len(text)
    return data


class RunTrace:
    """Writes events to ``trace.jsonl`` as they happen."""

    def __init__(
        self,
        run_dir: Path,
        *,
        record_text: bool = False,
        save_screenshots: bool = False,
    ) -> None:
        self.run_dir = Path(run_dir)
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.run_dir / "trace.jsonl"
        self.record_text = record_text
        self.save_screenshots = save_screenshots
        self.events: list[dict[str, Any]] = []
        self._file = self.path.open("w", encoding="utf-8", newline="\n")

    def log(self, kind: str, **fields: Any) -> dict[str, Any]:
        event: dict[str, Any] = {"type": kind, "at": utc_now()}
        event.update(fields)
        line = json.dumps(event, ensure_ascii=False, allow_nan=False)
        self._file.write(line + "\n")
        self._file.flush()
        self.events.append(event)
        return event

    def start(self, **meta: Any) -> dict[str, Any]:
        return self.log("run_start", **meta)

    def save_screenshot(self, step: int, image: Image.Image) -> str:
        shots = self.run_dir / "shots"
        shots.mkdir(exist_ok=True)
        relative = f"shots/step-{step:03d}.jpg"
        image.convert("RGB").save(self.run_dir / relative, format="JPEG", quality=85)
        return relative

    def close(self) -> None:
        if not self._file.closed:
            self._file.close()

    def __enter__(self) -> "RunTrace":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()


def trace_path_for(run_dir_or_file: str | Path) -> Path:
    path = Path(run_dir_or_file)
    if path.is_dir():
        path = path / "trace.jsonl"
    return path


def read_trace(run_dir_or_file: str | Path) -> list[dict[str, Any]]:
    path = trace_path_for(run_dir_or_file)
    if not path.is_file():
        raise TraceError(f"No trace found at {path}. Pass a run directory or a trace.jsonl file.")
    events: list[dict[str, Any]] = []
    try:
        with path.open("r", encoding="utf-8") as handle:
            for number, line in enumerate(handle, start=1):
                if not line.strip():
                    continue
                try:
                    event = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise TraceError(f"{path}:{number} is not valid JSON: {exc.msg}") from exc
                if not isinstance(event, dict):
                    raise TraceError(f"{path}:{number} is not a JSON object.")
                events.append(event)
    except OSError as exc:
        raise TraceError(f"Could not read trace {path}: {exc}") from exc
    if not events:
        raise TraceError(f"Trace {path} is empty.")
    return events
