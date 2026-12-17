"""The small action vocabulary a model may use, plus strict parsing."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Mapping

from .errors import ActionError

ACTION_KINDS = (
    "click",
    "double_click",
    "right_click",
    "drag",
    "scroll",
    "type",
    "key",
    "wait",
    "finish",
    "invoke",
    "set_value",
    "toggle",
    "select",
    "focus",
)

POINTER_ACTIONS = frozenset({"click", "double_click", "right_click"})
ELEMENT_ACTIONS = frozenset({"invoke", "set_value", "toggle", "select", "focus"})
POINTER_FAMILY = POINTER_ACTIONS | {"drag", "scroll"}

MAX_TEXT_CHARS = 2000
MAX_REASON_CHARS = 500
MAX_KEYS_CHARS = 64
MAX_WAIT_SECONDS = 5.0
MAX_SCROLL_AMOUNT = 10

KEY_ALIASES = {
    "escape": "esc",
    "return": "enter",
    "control": "ctrl",
    "command": "cmd",
    "windows": "win",
    "del": "delete",
    "pgup": "pageup",
    "pgdn": "pagedown",
    "page_up": "pageup",
    "page_down": "pagedown",
    "arrowup": "up",
    "arrowdown": "down",
    "arrowleft": "left",
    "arrowright": "right",
    "spacebar": "space",
    "caps_lock": "capslock",
}

NAMED_KEYS = frozenset(
    {
        "enter",
        "esc",
        "tab",
        "space",
        "backspace",
        "delete",
        "insert",
        "home",
        "end",
        "pageup",
        "pagedown",
        "up",
        "down",
        "left",
        "right",
        "win",
        "cmd",
        "ctrl",
        "alt",
        "shift",
        "capslock",
        "printscreen",
        "pause",
    }
)

_SCHEMA: dict[str, tuple[frozenset[str], frozenset[str]]] = {
    "click": (frozenset({"x", "y"}), frozenset()),
    "double_click": (frozenset({"x", "y"}), frozenset()),
    "right_click": (frozenset({"x", "y"}), frozenset()),
    "drag": (frozenset({"x1", "y1", "x2", "y2"}), frozenset()),
    "scroll": (
        frozenset({"x", "y", "direction"}),
        frozenset({"amount"}),
    ),
    "type": (frozenset({"text"}), frozenset()),
    "key": (frozenset({"keys"}), frozenset()),
    "wait": (frozenset(), frozenset({"seconds"})),
    "finish": (frozenset({"summary"}), frozenset()),
    "invoke": (frozenset({"element_id"}), frozenset()),
    "set_value": (frozenset({"element_id", "text"}), frozenset()),
    "toggle": (frozenset({"element_id"}), frozenset()),
    "select": (frozenset({"element_id"}), frozenset()),
    "focus": (frozenset({"element_id"}), frozenset()),
}

_ELEMENT_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,32}")

_COORD_FIELDS = frozenset({"x", "y", "x1", "y1", "x2", "y2"})


@dataclass(frozen=True)
class Action:
    """One proposed step. ``args`` holds validated action-specific fields."""

    kind: str
    args: Mapping[str, Any] = field(default_factory=dict)
    reason: str = ""

    def to_dict(self, *, include_reason: bool = True) -> dict[str, Any]:
        data: dict[str, Any] = {"action": self.kind}
        data.update(self.args)
        if include_reason and self.reason:
            data["reason"] = self.reason
        return data

    def brief(self) -> str:
        """A compact single-line description for history and prompts."""
        if self.kind in POINTER_ACTIONS:
            return f"{self.kind}({self.args['x']}, {self.args['y']})"
        if self.kind == "drag":
            return (
                f"drag({self.args['x1']}, {self.args['y1']} -> "
                f"{self.args['x2']}, {self.args['y2']})"
            )
        if self.kind == "scroll":
            return (
                f"scroll({self.args['direction']} {self.args.get('amount', 3)} "
                f"at {self.args['x']}, {self.args['y']})"
            )
        if self.kind == "type":
            text = self.args["text"]
            preview = text if len(text) <= 48 else text[:45] + "..."
            return f"type({preview!r})"
        if self.kind == "key":
            return f"key({self.args['keys']})"
        if self.kind == "wait":
            return f"wait({self.args.get('seconds', 0.5)})"
        if self.kind == "invoke":
            return f"invoke({self.args['element_id']})"
        if self.kind == "set_value":
            text = self.args["text"]
            preview = text if len(text) <= 40 else text[:37] + "..."
            return f"set_value({self.args['element_id']}, {preview!r})"
        if self.kind in {"toggle", "select", "focus"}:
            return f"{self.kind}({self.args['element_id']})"
        return f"finish({self.args.get('summary', '')[:60]!r})"


def normalize_key_combo(keys: str) -> str:
    """Normalize ``Ctrl + S`` into ``ctrl+s`` using canonical key names."""
    tokens = [token.strip().lower() for token in keys.split("+") if token.strip()]
    if not tokens:
        raise ActionError("key.keys must name at least one key, for example 'ctrl+s'.")
    normalized = []
    seen = set()
    for token in tokens:
        token = KEY_ALIASES.get(token, token)
        if token not in seen:
            normalized.append(token)
            seen.add(token)
    return "+".join(normalized)


def _validate_key_token(token: str) -> bool:
    if token in NAMED_KEYS:
        return True
    if re.fullmatch(r"[a-z0-9]", token):
        return True
    if re.fullmatch(r"f([1-9]|1[0-9]|2[0-4])", token):
        return True
    return False


def normalize_keys(keys: str) -> str:
    combo = normalize_key_combo(keys)
    for token in combo.split("+"):
        if not _validate_key_token(token):
            raise ActionError(
                f"Unsupported key {token!r}. Use letters, digits, f1-f24, or names "
                "such as enter, tab, esc, ctrl, alt, shift, win, left, delete."
            )
    return combo


def _coerce_int(value: Any, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ActionError(f"{field_name} must be a number.")
    if isinstance(value, float):
        if not value.is_integer():
            raise ActionError(f"{field_name} must be a whole pixel coordinate.")
        value = int(value)
    if value < 0:
        raise ActionError(f"{field_name} must not be negative.")
    return value


def _coerce_str(value: Any, field_name: str) -> str:
    if not isinstance(value, str):
        raise ActionError(f"{field_name} must be a string.")
    return value


def validate_action(action: Action, image_size: tuple[int, int] | None = None) -> Action:
    """Validate action arguments, optionally against the observed image size.

    Returns a normalized copy (for example, canonical key names) so every
    downstream consumer sees the same values.
    """
    if action.kind not in _SCHEMA:
        raise ActionError(
            f"Unknown action {action.kind!r}. Use one of: {', '.join(ACTION_KINDS)}."
        )
    required, optional = _SCHEMA[action.kind]
    unknown = set(action.args) - required - optional
    if unknown:
        raise ActionError(
            f"Unexpected field(s) for {action.kind}: {', '.join(sorted(unknown))}."
        )
    missing = required - set(action.args)
    if missing:
        raise ActionError(
            f"Missing field(s) for {action.kind}: {', '.join(sorted(missing))}."
        )

    reason = action.reason if isinstance(action.reason, str) else ""
    reason = reason.strip()[:MAX_REASON_CHARS]

    args: dict[str, Any] = {}
    for name, value in action.args.items():
        if name in _COORD_FIELDS:
            args[name] = _coerce_int(value, name)
        elif name == "direction":
            direction = _coerce_str(value, "direction").strip().lower()
            if direction not in {"up", "down"}:
                raise ActionError("scroll.direction must be 'up' or 'down'.")
            args[name] = direction
        elif name == "amount":
            amount = _coerce_int(value, "amount")
            if not 1 <= amount <= MAX_SCROLL_AMOUNT:
                raise ActionError(f"scroll.amount must be between 1 and {MAX_SCROLL_AMOUNT}.")
            args[name] = amount
        elif name == "text":
            text = _coerce_str(value, "text")
            if not text:
                raise ActionError(f"{action.kind}.text must not be empty.")
            if len(text) > MAX_TEXT_CHARS:
                raise ActionError(f"{action.kind}.text is too long (limit {MAX_TEXT_CHARS} characters).")
            args[name] = text
        elif name == "keys":
            keys = _coerce_str(value, "keys")
            if len(keys) > MAX_KEYS_CHARS:
                raise ActionError(f"key.keys is too long (limit {MAX_KEYS_CHARS} characters).")
            args[name] = normalize_keys(keys)
        elif name == "seconds":
            seconds = value
            if isinstance(seconds, bool) or not isinstance(seconds, (int, float)):
                raise ActionError("wait.seconds must be a number.")
            seconds = round(float(seconds), 2)
            if not 0.1 <= seconds <= MAX_WAIT_SECONDS:
                raise ActionError(f"wait.seconds must be between 0.1 and {MAX_WAIT_SECONDS}.")
            args[name] = seconds
        elif name == "summary":
            summary = _coerce_str(value, "summary").strip()
            args[name] = summary[:500]
        elif name == "element_id":
            element_id = _coerce_str(value, "element_id").strip()
            if not _ELEMENT_ID_RE.fullmatch(element_id):
                raise ActionError("element_id must look like 'e3' (letters, digits, _ or -, up to 32).")
            args[name] = element_id

    if action.kind == "scroll" and "amount" not in args:
        args["amount"] = 3
    if action.kind == "wait" and "seconds" not in args:
        args["seconds"] = 0.5

    if image_size is not None:
        width, height = image_size
        for name in _COORD_FIELDS & set(args):
            limit = width if name in {"x", "x1", "x2"} else height
            if args[name] >= limit:
                raise ActionError(
                    f"{name}={args[name]} is outside the observed screenshot "
                    f"({width}x{height}). Coordinates must be pixels in that image."
                )

    return Action(kind=action.kind, args=args, reason=reason)


def _as_mapping(data: Mapping[str, Any]) -> dict[str, Any]:
    return dict(data)


def _extract_json_object(text: str) -> str:
    """Return the first balanced JSON object embedded in model output."""
    start = text.find("{")
    if start == -1:
        raise ActionError("Response did not contain a JSON object.")
    depth = 0
    in_string = False
    escaped = False
    for index in range(start, len(text)):
        char = text[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[start : index + 1]
    raise ActionError("Response contained an unfinished JSON object.")


def parse_action(value: str | Mapping[str, Any], image_size: tuple[int, int] | None = None) -> Action:
    """Parse one action from a mapping or from model text containing JSON."""
    if isinstance(value, Mapping):
        data: Any = _as_mapping(value)
    elif isinstance(value, str):
        text = value.strip()
        if text.startswith("```"):
            lines = text.splitlines()
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip().startswith("```"):
                lines = lines[:-1]
            text = "\n".join(lines).strip()
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            try:
                data = json.loads(_extract_json_object(text))
            except json.JSONDecodeError as exc:
                raise ActionError(f"Could not parse JSON action: {exc.msg}.") from exc
    else:
        raise ActionError("Action must be a JSON object or a string containing one.")

    if not isinstance(data, dict):
        raise ActionError("An action must be a single JSON object.")
    kind = data.get("action")
    if not isinstance(kind, str):
        raise ActionError("Action is missing the string field 'action'.")
    kind = kind.strip().lower()
    args = {key: val for key, val in data.items() if key not in {"action", "reason"}}
    reason = data.get("reason", "")
    return validate_action(Action(kind=kind, args=args, reason=reason), image_size=image_size)
