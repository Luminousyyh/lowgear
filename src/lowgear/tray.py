"""System tray integration (pystray, lazy). Menu actions are pure mappings so
they can be tested without a desktop tray."""

from __future__ import annotations

import threading
from typing import Callable

from PIL import Image, ImageDraw

MENU_ACTIONS: tuple[tuple[str, str], ...] = (
    ("Ask Lowgear", "panel"),
    ("Open Control Desk", "open"),
    ("Stop / Pause", "stop"),
    ("Guide from current goal", "guide"),
    ("Start Live Voice", "live"),
    ("Quit Lowgear", "quit"),
)


def tray_icon_image(size: int = 64) -> Image.Image:
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((2, 2, size - 2, size - 2), radius=size // 5, fill=(31, 33, 29))
    left, right = int(size * 0.27), int(size * 0.73)
    width = max(2, size // 20)
    draw.line((left, size * 0.2, left, size * 0.8), fill=(244, 238, 225), width=width)
    draw.line((right, size * 0.2, right, size * 0.8), fill=(244, 238, 225), width=width)
    draw.line((left, size * 0.46, right, size * 0.46), fill=(244, 238, 225), width=width)
    r = max(3, size // 10)
    draw.ellipse((right - r, int(size * 0.26) - r, right + r, int(size * 0.26) + r), fill=(196, 120, 34))
    return image


class TrayController:
    def __init__(self, on_action: Callable[[str], None]) -> None:
        self._on_action = on_action
        self._icon = None
        self._thread: threading.Thread | None = None

    @property
    def active(self) -> bool:
        return self._icon is not None

    def menu_actions(self) -> list[tuple[str, str]]:
        return list(MENU_ACTIONS)

    def dispatch(self, action: str) -> None:
        """Send a menu action to the UI thread; never touches Tk from here."""
        self._on_action(action)

    def start(self) -> bool:
        if self._icon is not None:
            return True
        try:
            import pystray
        except Exception:
            return False
        try:
            # pystray passes the icon to one-argument callbacks, even with a default.
            def handler(action):
                return lambda icon, item: self.dispatch(action)

            items = [pystray.MenuItem(label, handler(action)) for label, action in MENU_ACTIONS]
            icon = pystray.Icon("lowgear", tray_icon_image(), "Lowgear", menu=pystray.Menu(*items))
            self._icon = icon
            self._thread = threading.Thread(target=icon.run, daemon=True)
            self._thread.start()
            return True
        except Exception:
            self._icon = None
            return False

    def stop(self) -> None:
        icon, self._icon = self._icon, None
        if icon is not None:
            try:
                icon.stop()
            except Exception:
                pass
