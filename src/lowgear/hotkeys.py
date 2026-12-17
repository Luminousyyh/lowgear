"""A global double-Esc emergency stop for live runs.

The detector is a plain object so it can be tested without an OS keyboard hook.
Only the ``EmergencyHotkey`` wrapper touches pynput, and only when started.
"""

from __future__ import annotations

import time
from typing import Callable

DEFAULT_WINDOW_SECONDS = 0.8


class DoubleEscapeDetector:
    """Returns True when Esc is pressed twice within ``window`` seconds."""

    def __init__(self, window: float = DEFAULT_WINDOW_SECONDS) -> None:
        self.window = window
        self._last: float | None = None

    def press(self, now: float | None = None) -> bool:
        current = time.monotonic() if now is None else now
        if self._last is not None:
            delta = current - self._last
            if 0 <= delta <= self.window:
                self._last = None
                return True
        self._last = current
        return False

    def reset(self) -> None:
        self._last = None


class EmergencyHotkey:
    """Listen for a double Esc anywhere on the desktop and call ``on_trigger``.

    The listener does not suppress keys, so Esc still reaches the focused app.
    """

    def __init__(
        self,
        on_trigger: Callable[[], None],
        window: float = DEFAULT_WINDOW_SECONDS,
    ) -> None:
        self._on_trigger = on_trigger
        self._detector = DoubleEscapeDetector(window)
        self._listener = None
        self._escape_key = None

    def start(self) -> None:
        if self._listener is not None:
            return
        try:
            from pynput import keyboard
        except Exception as exc:
            raise RuntimeError(
                "The global hotkey needs pynput. Install the project normally or "
                f"pass --no-hotkey. Underlying error: {exc}"
            ) from exc
        self._escape_key = keyboard.Key.esc
        listener = keyboard.Listener(on_press=self._on_press)
        listener.daemon = True
        listener.start()
        self._listener = listener

    def _on_press(self, key) -> None:
        if self._escape_key is not None and key == self._escape_key:
            if self._detector.press():
                self._on_trigger()

    def stop(self) -> None:
        listener, self._listener = self._listener, None
        if listener is not None:
            try:
                listener.stop()
            except Exception:
                pass

    def __enter__(self) -> "EmergencyHotkey":
        self.start()
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.stop()
