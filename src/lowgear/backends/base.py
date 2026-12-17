"""Backend contract: one object that can observe a screen and carry out actions."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from PIL import Image

from ..actions import Action


@dataclass(frozen=True)
class Capture:
    """A raw screen image and the metadata observed alongside it."""

    image: Image.Image
    screen_size: tuple[int, int]
    cursor: tuple[int, int] | None = None
    view: str = ""  # optional accessibility-tree text for background mode
    values: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class Geometry:
    """Maps pixels in the (possibly resized) observation to real screen pixels."""

    screen_size: tuple[int, int]
    image_size: tuple[int, int]
    offset: tuple[int, int] = (0, 0)

    def to_screen(self, x: int, y: int) -> tuple[int, int]:
        screen_w, screen_h = self.screen_size
        image_w, image_h = self.image_size
        if image_w <= 0 or image_h <= 0:
            raise ValueError("image_size must be positive")
        sx = min(screen_w - 1, max(0, round(x * screen_w / image_w)))
        sy = min(screen_h - 1, max(0, round(y * screen_h / image_h)))
        return sx + self.offset[0], sy + self.offset[1]


class Backend(ABC):
    """The two things the loop needs from the outside world."""

    name = "backend"

    @abstractmethod
    def capture(self) -> Capture:
        """Return a fresh screen capture and the current cursor position."""

    @abstractmethod
    def execute(self, action: Action, geometry: Geometry) -> str:
        """Carry out a validated, non-finish action and describe what happened."""
