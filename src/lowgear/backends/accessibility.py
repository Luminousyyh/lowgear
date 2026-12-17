"""Background mode: observe the foreground window's UI Automation tree and act
through control patterns without moving the mouse or typing into another app.

Windows-first. `uiautomation` is imported lazily; tests inject fake controls.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Any

from PIL import Image, ImageDraw

from ..actions import ELEMENT_ACTIONS, Action
from ..errors import BackendError
from ..fonts import load_font
from .base import Backend, Capture, Geometry
from .desktop import DesktopBackend

ACTIONABLE_ROLES = {
    "Button",
    "Edit",
    "CheckBox",
    "RadioButton",
    "ComboBox",
    "ListItem",
    "MenuItem",
    "TabItem",
    "Hyperlink",
    "TreeItem",
    "Slider",
    "Spinner",
}
CONTEXT_ROLES = {"Window", "Pane", "Group", "Tab", "ToolBar", "MenuBar", "Menu", "List", "Tree", "Document", "Text"}
MAX_DEPTH = 5
MAX_NODES = 90
MAX_VALUE_CHARS = 80


@dataclass
class UiNode:
    control: Any
    depth: int
    role: str
    name: str
    value: str
    enabled: bool
    password: bool
    rect: tuple[int, int, int, int] | None
    element_id: str | None = None

    @property
    def actionable(self) -> bool:
        return self.element_id is not None


def _safe(getter, default=None):
    try:
        value = getter()
    except Exception:
        return default
    return default if value is None else value


def _role_of(control: Any) -> str:
    raw = _safe(lambda: getattr(control, "ControlTypeName", ""), "") or ""
    if isinstance(raw, str):
        return raw[:-7] if raw.endswith("Control") else raw
    return ""


def _rect_of(control: Any) -> tuple[int, int, int, int] | None:
    rect = _safe(lambda: control.BoundingRectangle, None)
    if rect is None:
        return None
    left = int(_safe(lambda: rect.left, 0) or 0)
    top = int(_safe(lambda: rect.top, 0) or 0)
    right = int(_safe(lambda: rect.right, 0) or 0)
    bottom = int(_safe(lambda: rect.bottom, 0) or 0)
    if right <= left or bottom <= top:
        return None
    return (left, top, right - left, bottom - top)


def _value_of(control: Any, role: str, password: bool) -> str:
    if password or role not in {"Edit", "ComboBox", "Document", "Spinner"}:
        return ""
    pattern = _safe(lambda: control.GetValuePattern(), None)
    if pattern is None:
        return ""
    value = _safe(lambda: getattr(pattern, "Value", ""), "") or ""
    if not isinstance(value, str):
        return ""
    return " ".join(value.split())[:MAX_VALUE_CHARS]


def walk_tree(root: Any, *, max_depth: int = MAX_DEPTH, max_nodes: int = MAX_NODES,
              include=None) -> list[UiNode]:
    """Depth-first walk of a duck-typed UIA tree. Assigns e1.. IDs to actionable roles."""
    nodes: list[UiNode] = []
    counter = [0]

    def visit(control: Any, depth: int) -> None:
        if control is None or len(nodes) >= max_nodes or (include and not include(control)):
            return
        role = _role_of(control)
        if not role:
            return
        name = " ".join(str(_safe(lambda: getattr(control, "Name", ""), "") or "").split())[:80]
        if role not in ACTIONABLE_ROLES and role not in CONTEXT_ROLES:
            return
        password = bool(_safe(lambda: getattr(control, "IsPassword", False), False))
        if password:
            name = "Password"
        enabled = bool(_safe(lambda: getattr(control, "IsEnabled", True), True))
        value = _value_of(control, role, password)
        node = UiNode(
            control=control,
            depth=depth,
            role=role,
            name=name,
            value=value,
            enabled=enabled,
            password=password,
            rect=_rect_of(control),
        )
        if role in ACTIONABLE_ROLES:
            counter[0] += 1
            node.element_id = f"e{counter[0]}"
        nodes.append(node)
        if depth >= max_depth:
            return
        children = _safe(lambda: control.GetChildren(), []) or []
        for child in children:
            if len(nodes) >= max_nodes:
                break
            visit(child, depth + 1)

    visit(root, 0)
    return nodes


def format_tree(nodes: list[UiNode]) -> str:
    lines: list[str] = []
    for node in nodes:
        indent = "  " * node.depth
        label = f"{node.role} {node.name!r}"
        if node.element_id:
            extras = []
            if node.value:
                extras.append(f"value={node.value!r}")
            if node.password:
                extras.append("password:true")
            if not node.enabled:
                extras.append("disabled")
            tail = (" " + " ".join(extras)) if extras else ""
            lines.append(f"{indent}{node.element_id} {label}{tail}")
        else:
            flags = []
            if node.password:
                flags.append("password:true")
            if not node.enabled:
                flags.append("disabled")
            tail = (" " + " ".join(flags)) if flags else ""
            lines.append(f"{indent}{label}{tail}")
    return "\n".join(lines)


def annotate_image(image: Image.Image, nodes: list[UiNode]) -> Image.Image:
    annotated = image.convert("RGB").copy()
    draw = ImageDraw.Draw(annotated)
    font = load_font(12, True)
    width, height = annotated.size
    for node in nodes:
        if not node.element_id or node.rect is None:
            continue
        x, y, w, h = node.rect
        left, top = max(0, x), max(0, y)
        right, bottom = min(width - 1, x + w), min(height - 1, y + h)
        if right <= left or bottom <= top:
            continue
        color = (185, 107, 28) if not node.password else (158, 64, 52)
        draw.rectangle((left, top, right, bottom), outline=color, width=2)
        text = node.element_id
        box_w = 8 + int(font.getlength(text))
        bx, by = max(0, left), max(0, top - 17)
        draw.rectangle((bx, by, bx + box_w, by + 17), fill=color)
        draw.text((bx + 4, by + 1), text, font=font, fill=(255, 250, 240))
    return annotated


class AccessibilityBackend(Backend):
    """Use UI Automation for observation and actions; pointer never moves."""

    name = "background"

    def __init__(self, desktop: Backend | None = None) -> None:
        self._desktop = desktop or DesktopBackend()
        self._auto = None
        self._last_app = None
        self._elements: dict[str, tuple[Any, UiNode]] = {}

    def _load(self):
        if self._auto is None:
            try:
                import uiautomation as auto
            except Exception as exc:
                raise BackendError(
                    'Background mode needs the Windows UI Automation extra. Install it with '
                    '`python -m pip install "uiautomation>=2.0"` and try again. '
                    f"Underlying error: {exc}"
                ) from exc
            self._auto = auto
        return self._auto

    def _foreground_root(self):
        auto = self._load()
        try:
            control = auto.GetForegroundControl()
        except Exception as exc:
            raise BackendError(f"Could not read the foreground window with UI Automation: {exc}") from exc
        if control is None:
            raise BackendError("No foreground window is available for background mode.")
        if getattr(control, "ProcessId", None) == os.getpid():
            if self._last_app is None or not self._last_app.Exists(0, 0):
                raise BackendError("Select the target app during the countdown before starting Background.")
            return self._last_app
        self._last_app = control
        return control

    def capture(self) -> Capture:
        base = self._desktop.capture()
        root = self._foreground_root()
        nodes = walk_tree(root)
        self._elements = {
            node.element_id: (node.control, node)
            for node in nodes
            if node.element_id
        }
        view = format_tree(nodes)
        if not view:
            raise BackendError(
                "The foreground window exposed no usable UI Automation controls. "
                "Try drive mode for this app."
            )
        image = annotate_image(base.image, nodes)
        return Capture(
            image=image,
            screen_size=base.screen_size,
            cursor=base.cursor,
            view=view,
        )

    def _resolve(self, element_id: str) -> tuple[Any, UiNode]:
        entry = self._elements.get(element_id)
        if entry is None:
            raise BackendError(
                f"Element {element_id!r} is not in the latest observation. "
                "Wait for a fresh screenshot and use an ID from its tree."
            )
        return entry

    def target_for(self, action):
        entry = self._elements.get(action.args.get("element_id"))
        if entry and entry[1].rect:
            x, y, width, height = entry[1].rect
            return x + width // 2, y + height // 2
        return None

    def target_label(self, action):
        eid = action.args.get("element_id")
        entry = self._elements.get(eid)
        return f"{eid}  ·  {entry[1].role}  {entry[1].name[:34]}" if entry else ""

    def execute(self, action: Action, geometry: Geometry) -> str:
        kind = action.kind
        if kind == "wait":
            seconds = action.args.get("seconds", 0.5)
            time.sleep(seconds)
            return f"Waited {seconds:g}s."
        if kind not in ELEMENT_ACTIONS:
            raise BackendError(
                f"'{kind}' is not available in background mode. Use element actions or drive mode."
            )
        element_id = action.args["element_id"]
        control, info = self._resolve(element_id)
        label = f"{element_id} ({info.role} {info.name!r})"
        try:
            if kind == "set_value":
                if info.password:
                    raise BackendError("Refusing to set a password field in background mode.")
                pattern = control.GetValuePattern()
                if pattern is None:
                    raise BackendError(f"{label} does not support SetValue. Use drive mode or another control.")
                pattern.SetValue(action.args["text"])
                return f"Set {element_id} ({info.role} {info.name!r}) to {len(action.args['text'])} characters."
            if kind == "invoke":
                pattern = control.GetInvokePattern()
                if pattern is None:
                    raise BackendError(f"{label} does not support Invoke. Use drive mode for this control.")
                pattern.Invoke()
                return f"Invoked {label}."
            if kind == "toggle":
                pattern = control.GetTogglePattern()
                if pattern is None:
                    raise BackendError(f"{label} does not support Toggle. Use drive mode for this control.")
                pattern.Toggle()
                return f"Toggled {label}."
            if kind == "select":
                pattern = control.GetSelectionItemPattern()
                if pattern is None:
                    raise BackendError(f"{label} does not support Select. Use drive mode for this control.")
                pattern.Select()
                return f"Selected {label}."
            if kind == "focus":
                control.SetFocus()
                return f"Focused {label}."
        except BackendError:
            raise
        except Exception as exc:
            raise BackendError(
                f"Background action {kind!r} on {label} failed: {exc}. "
                "The control may not expose a UI Automation pattern; try drive mode."
            ) from exc
        raise BackendError(f"Unsupported background action {kind!r}.")
