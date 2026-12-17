"""The real desktop backend: Pillow for capture, PyAutoGUI for input.

Third-party GUI modules are imported on first use. That keeps ``lowgear demo``,
tests, and ``lowgear --help`` usable on machines without a display.
"""

from __future__ import annotations

import platform
import sys
import time

from ..actions import Action
from ..errors import BackendError
from .base import Backend, Capture, Geometry

_CLIPBOARD_RESTORE_DELAY = 0.2


class DesktopBackend(Backend):
    name = "desktop"

    def __init__(self) -> None:
        self._pg = None
        self._clipboard = None

    def _load(self):
        if self._pg is None:
            try:
                import pyautogui
            except Exception as exc:  # ImportError, KeyError('DISPLAY'), Xlib errors
                raise BackendError(
                    "The desktop input backend is unavailable. On Windows install "
                    "the project normally; on Linux run under X11 with a display, "
                    "and on macOS grant Accessibility and Screen Recording access. "
                    f"Underlying error: {exc}"
                ) from exc
            pyautogui.FAILSAFE = True
            pyautogui.PAUSE = 0.05
            self._pg = pyautogui
        return self._pg

    def _load_clipboard(self):
        if self._clipboard is None:
            try:
                import pyperclip
            except Exception as exc:
                raise BackendError(
                    "pyperclip is required for typing text. Install the project with "
                    "its normal dependencies and try again."
                ) from exc
            self._clipboard = pyperclip
        return self._clipboard

    def _tokens(self, keys: str) -> list[str]:
        self._load()
        if sys.platform == "darwin":
            cmd_key, win_key = "command", "win"
        elif sys.platform.startswith("win"):
            cmd_key, win_key = "winleft", "winleft"
        else:
            cmd_key, win_key = "win", "win"
        mapping = {
            "cmd": cmd_key,
            "win": win_key,
            "enter": "enter",
            "esc": "esc",
            "ctrl": "ctrl",
            "alt": "alt",
            "shift": "shift",
            "capslock": "capslock",
        }
        return [mapping.get(token, token) for token in keys.split("+")]

    def capture(self) -> Capture:
        pg = self._load()
        try:
            from PIL import ImageGrab

            image = ImageGrab.grab()
        except Exception as exc:
            raise BackendError(
                "Could not capture the primary display. Check screen-recording "
                f"permissions and that a display is attached. Underlying error: {exc}"
            ) from exc
        if image is None:
            raise BackendError("Screen capture returned no image.")
        image = image.convert("RGB")
        try:
            cursor = tuple(int(v) for v in pg.position())
        except Exception:
            cursor = None
        return Capture(image=image, screen_size=image.size, cursor=cursor)

    def _paste_text(self, text: str) -> None:
        pg = self._load()
        clipboard = self._load_clipboard()
        previous = None
        try:
            previous = clipboard.paste()
        except Exception:
            previous = None
        paste_combo = ("command", "v") if platform.system() == "Darwin" else ("ctrl", "v")
        try:
            try:
                clipboard.copy(text)
                pg.hotkey(*paste_combo)
                time.sleep(_CLIPBOARD_RESTORE_DELAY)
            except Exception as clipboard_exc:
                if text.isascii():
                    pg.write(text, interval=0.01)
                else:
                    raise BackendError(
                        "Could not type non-ASCII text through the clipboard: "
                        f"{clipboard_exc}"
                    ) from clipboard_exc
        finally:
            if isinstance(previous, str):
                try:
                    clipboard.copy(previous)
                except Exception:
                    pass

    def execute(self, action: Action, geometry: Geometry) -> str:
        pg = self._load()
        kind = action.kind
        args = action.args
        try:
            if kind == "click":
                x, y = geometry.to_screen(args["x"], args["y"])
                pg.click(x, y)
                return f"Clicked at ({x}, {y})."
            if kind == "double_click":
                x, y = geometry.to_screen(args["x"], args["y"])
                pg.doubleClick(x, y)
                return f"Double-clicked at ({x}, {y})."
            if kind == "right_click":
                x, y = geometry.to_screen(args["x"], args["y"])
                pg.rightClick(x, y)
                return f"Right-clicked at ({x}, {y})."
            if kind == "drag":
                x1, y1 = geometry.to_screen(args["x1"], args["y1"])
                x2, y2 = geometry.to_screen(args["x2"], args["y2"])
                pg.moveTo(x1, y1)
                pg.dragTo(x2, y2, duration=0.4, button="left")
                return f"Dragged from ({x1}, {y1}) to ({x2}, {y2})."
            if kind == "scroll":
                x, y = geometry.to_screen(args["x"], args["y"])
                amount = args.get("amount", 3)
                pg.scroll(amount if args["direction"] == "up" else -amount, x=x, y=y)
                return f"Scrolled {args['direction']} {amount} click(s) at ({x}, {y})."
            if kind == "type":
                self._paste_text(args["text"])
                return f"Typed {len(args['text'])} character(s)."
            if kind == "key":
                tokens = self._tokens(args["keys"])
                if len(tokens) == 1:
                    pg.press(tokens[0])
                else:
                    pg.hotkey(*tokens)
                return f"Pressed {args['keys']}."
            if kind == "wait":
                seconds = args.get("seconds", 0.5)
                time.sleep(seconds)
                return f"Waited {seconds:g}s."
        except BackendError:
            raise
        except Exception as exc:
            if exc.__class__.__name__ == "FailSafeException":
                raise BackendError(
                    "PyAutoGUI's corner fail-safe stopped the action. Move the pointer "
                    "away from a screen corner before continuing."
                ) from exc
            raise BackendError(f"Desktop action {kind!r} failed: {exc}") from exc
        raise BackendError(f"Unsupported desktop action {kind!r}.")
