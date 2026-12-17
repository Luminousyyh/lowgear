"""Guide mode: annotate the screen, never send input."""

from __future__ import annotations

from typing import Callable

from ..actions import Action
from ..errors import BackendError
from ..overlay import TkGuideOverlay, describe
from .base import Backend, Capture, Geometry
from .desktop import DesktopBackend


class GuideBackend(Backend):
    name = "guide"

    def __init__(self, desktop: Backend | None = None, overlay=None, on_stop: Callable[[], None] | None = None) -> None:
        self._desktop = desktop or DesktopBackend()
        self._overlay = overlay or TkGuideOverlay()
        self._on_stop = on_stop

    def capture(self) -> Capture:
        return self._desktop.capture()

    def execute(self, action: Action, geometry: Geometry) -> str:
        result = self._overlay.show(action, geometry, action.reason)
        if result == "stop":
            if self._on_stop is not None:
                self._on_stop()
            raise BackendError("Guide stopped by the user; no input was sent.")
        annotation = describe(action, geometry)
        return f"Guide shown at {annotation.points} (no input sent)." if annotation.points else f"Guided: {annotation.title} (no input sent)."
