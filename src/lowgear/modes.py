"""Execution modes shared by the CLI, control desk, and MCP server."""

from __future__ import annotations

MODES = ("dry-run", "drive", "background", "guide")
ACTING_MODES = ("drive", "background")


def resolve_mode(mode: str | None = None, live: bool = False) -> str:
    """`--live` is kept as an alias for the drive mode."""
    chosen = (mode or "").strip().lower()
    if chosen and chosen not in MODES:
        raise ValueError(f"Unknown mode {mode!r}; use one of: {', '.join(MODES)}.")
    if live and chosen in ("", "dry-run"):
        return "drive"
    if not chosen:
        return "drive" if live else "dry-run"
    return chosen


def wants_live(mode: str) -> bool:
    return mode in ACTING_MODES or mode == "guide"
