"""Global keyboard hooks: double-Esc emergency stop and hold-to-talk.

The state machines (`DoubleEscapeDetector`, `PushToTalkState`) are pure and
unit-tested; `GlobalHotkeys` is the thin pynput adapter, imported lazily.
"""

from __future__ import annotations

import os
import time
from typing import Callable

DEFAULT_WINDOW_SECONDS = 0.8
DEFAULT_PTT_COMBO = "ctrl+alt+space"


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


def parse_combo(text: str | None) -> frozenset[str]:
    raw = (text if text is not None else DEFAULT_PTT_COMBO).strip().lower()
    if raw in {"", "off", "none", "disabled"}:
        return frozenset()
    parts = [part.strip().strip("<>") for part in raw.split("+")]
    return frozenset(part for part in parts if part)


class PushToTalkState:
    """Tracks a held key combination; returns 'start' on press and 'stop' on release."""

    def __init__(self, combo: frozenset[str]) -> None:
        self.combo = frozenset(combo)
        self.down: set[str] = set()
        self.active = False

    def press(self, key: str) -> str | None:
        self.down.add(key)
        if self.combo and not self.active and self.combo <= self.down:
            self.active = True
            return "start"
        return None

    def release(self, key: str) -> str | None:
        self.down.discard(key)
        if self.active and key in self.combo:
            self.active = False
            return "stop"
        return None


class EmergencyHotkey:
    """Keep the v0.2 API: listen only for double Esc."""

    def __init__(self, on_trigger: Callable[[], None], window: float = DEFAULT_WINDOW_SECONDS) -> None:
        self._hotkeys = GlobalHotkeys(on_escape=on_trigger, ptt_combo=frozenset(), escape_window=window)

    def start(self) -> None:
        self._hotkeys.start()

    def stop(self) -> None:
        self._hotkeys.stop()

    def __enter__(self) -> "EmergencyHotkey":
        self.start()
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.stop()


def _key_name(key) -> str:
    from pynput import keyboard

    mapping = {
        keyboard.Key.esc: "esc",
        keyboard.Key.space: "space",
        keyboard.Key.ctrl: "ctrl",
        keyboard.Key.ctrl_l: "ctrl",
        keyboard.Key.ctrl_r: "ctrl",
        keyboard.Key.alt: "alt",
        keyboard.Key.alt_l: "alt",
        keyboard.Key.alt_r: "alt",
        keyboard.Key.alt_gr: "alt",
        keyboard.Key.shift: "shift",
        keyboard.Key.shift_l: "shift",
        keyboard.Key.shift_r: "shift",
        keyboard.Key.cmd: "cmd",
        keyboard.Key.cmd_l: "cmd",
        keyboard.Key.cmd_r: "cmd",
        keyboard.Key.enter: "enter",
        keyboard.Key.tab: "tab",
        keyboard.Key.backspace: "backspace",
    }
    if key in mapping:
        return mapping[key]
    char = getattr(key, "char", None)
    if isinstance(char, str) and char.strip():
        return char.strip().lower()
    name = getattr(key, "name", None)
    return (name or "unknown").lower()


class GlobalHotkeys:
    """One pynput listener for double-Esc and hold-to-talk."""

    def __init__(
        self,
        *,
        on_escape: Callable[[], None] | None = None,
        ptt_combo: frozenset[str] | None = None,
        on_ptt_start: Callable[[], None] | None = None,
        on_ptt_stop: Callable[[], None] | None = None,
        escape_window: float = DEFAULT_WINDOW_SECONDS,
        on_panel: Callable[[], None] | None = None,
    ) -> None:
        self._on_escape = on_escape
        self._on_panel = on_panel
        self._panel = PushToTalkState(parse_combo(os.getenv("LOWGEAR_PANEL_HOTKEY", "ctrl+shift+space")))
        self._ptt = PushToTalkState(ptt_combo if ptt_combo is not None else parse_combo(os.environ.get("LOWGEAR_PTT_HOTKEY")))
        self._on_ptt_start = on_ptt_start
        self._on_ptt_stop = on_ptt_stop
        self._escape = DoubleEscapeDetector(escape_window)
        self._listener = None

    def start(self) -> None:
        if self._listener is not None:
            return
        try:
            from pynput import keyboard
        except Exception as exc:
            raise RuntimeError(
                "Global hotkeys need pynput. Install the project normally or pass --no-hotkey. "
                f"Underlying error: {exc}"
            ) from exc
        listener = keyboard.Listener(on_press=self._press, on_release=self._release)
        listener.daemon = True
        listener.start()
        self._listener = listener

    def _press(self, key) -> None:
        name = _key_name(key)
        if self._on_panel and self._panel.press(name) == "start":
            self._on_panel()
        if name == "esc" and self._on_escape is not None and self._escape.press():
            self._on_escape()
        if self._ptt.press(name) == "start" and self._on_ptt_start is not None:
            self._on_ptt_start()

    def _release(self, key) -> None:
        name = _key_name(key)
        self._panel.release(name)
        if self._ptt.release(name) == "stop" and self._on_ptt_stop is not None:
            self._on_ptt_stop()

    def stop(self) -> None:
        listener, self._listener = self._listener, None
        if listener is not None:
            try:
                listener.stop()
            except Exception:
                pass

    def __enter__(self) -> "GlobalHotkeys":
        self.start()
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.stop()
