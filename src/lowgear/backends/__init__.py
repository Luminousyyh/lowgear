"""Desktop backends.

Only the light base types are imported here. ``DesktopBackend`` is loaded on
demand so tests and the offline demo never import PyAutoGUI.
"""

from .base import Backend, Capture, Geometry


def load_desktop_backend() -> Backend:
    from .desktop import DesktopBackend

    return DesktopBackend()


__all__ = ["Backend", "Capture", "Geometry", "load_desktop_backend"]
