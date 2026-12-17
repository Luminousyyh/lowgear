"""When Lowgear must slow down: confirmation modes and hard refusals."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum

from .actions import ELEMENT_ACTIONS, POINTER_FAMILY, Action, validate_action
from .errors import ActionError

CONFIRM_MODES = ("all", "risky", "none")
RISKY_ACTIONS = frozenset({"type", "drag", "right_click", "set_value"})
RISKY_KEY_MODIFIERS = frozenset({"ctrl", "alt", "win", "cmd"})
SENSITIVE_TEXT = re.compile(
    r"(?i)(delete|remove|erase|format|send|submit|purchase|buy now|pay|transfer|"
    r"password|secret|api[ _-]?key|uninstall|shutdown|restart|factory reset)"
)


class Decision(str, Enum):
    ALLOW = "allow"
    CONFIRM = "confirm"
    DENY = "deny"


@dataclass(frozen=True)
class PolicyResult:
    decision: Decision
    reason: str

    def to_dict(self) -> dict[str, str]:
        return {"decision": self.decision.value, "reason": self.reason}


def _hard_deny(action: Action) -> str | None:
    if action.kind == "key":
        tokens = set(action.args["keys"].split("+"))
        if {"ctrl", "alt", "delete"} <= tokens:
            return "ctrl+alt+delete is always refused."
    return None


class Policy:
    """Applies a confirmation mode without ever overriding a hard refusal."""

    def __init__(self, mode: str = "all", *, run_mode: str = "drive") -> None:
        if mode not in CONFIRM_MODES:
            raise ValueError(f"Unknown confirmation mode {mode!r}; use one of {CONFIRM_MODES}.")
        if run_mode not in {"dry-run", "drive", "background", "guide"}:
            raise ValueError(f"Unknown run mode {run_mode!r}.")
        self.mode = mode
        self.run_mode = run_mode

    def check(self, action: Action) -> PolicyResult:
        try:
            normalized = validate_action(action)
        except ActionError as exc:
            return PolicyResult(Decision.DENY, f"Invalid action: {exc}")

        denied = _hard_deny(normalized)
        if denied:
            return PolicyResult(Decision.DENY, denied)

        if normalized.kind == "finish":
            return PolicyResult(Decision.ALLOW, "Finishing the run needs no approval.")

        kind = normalized.kind
        if self.run_mode == "background":
            if kind in POINTER_FAMILY or kind in {"type", "key"}:
                return PolicyResult(
                    Decision.DENY,
                    f"'{kind}' needs real input and is not used in background mode. "
                    "Use element actions (invoke, set_value, toggle, select, focus) or drive mode.",
                )
        elif kind in ELEMENT_ACTIONS:
            return PolicyResult(
                Decision.DENY,
                f"'{kind}' is an element action for background mode; use coordinates or switch modes.",
            )

        if self.mode == "all":
            return PolicyResult(Decision.CONFIRM, "Every live action is confirmed in 'all' mode.")
        if self.mode == "none":
            return PolicyResult(Decision.ALLOW, "Confirmations are disabled.")

        # risky mode
        if normalized.kind in RISKY_ACTIONS:
            if normalized.kind in {"type", "set_value"} and SENSITIVE_TEXT.search(normalized.args["text"]):
                return PolicyResult(
                    Decision.CONFIRM,
                    "Typing text that mentions a sensitive operation requires approval.",
                )
            return PolicyResult(
                Decision.CONFIRM, f"'{normalized.kind}' requires approval in 'risky' mode."
            )
        if normalized.kind == "key":
            tokens = set(normalized.args["keys"].split("+"))
            if tokens & RISKY_KEY_MODIFIERS:
                return PolicyResult(
                    Decision.CONFIRM,
                    "A shortcut with a modifier key requires approval in 'risky' mode.",
                )
        return PolicyResult(
            Decision.ALLOW, f"'{normalized.kind}' is auto-approved in 'risky' mode."
        )
