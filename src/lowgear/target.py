"""Guard interactive Windows input against a focus change during approval."""

import ctypes
import os
from ctypes import wintypes

from .errors import BackendError


class WindowsFocus:
    def __init__(self):
        self.ui = ctypes.WinDLL("user32", use_last_error=True)
        self.ui.GetForegroundWindow.restype = wintypes.HWND
        self.ui.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        self.ui.SetForegroundWindow.argtypes = [wintypes.HWND]
        self.ui.WindowFromPoint.restype = wintypes.HWND
        self.ui.WindowFromPoint.argtypes = [wintypes.POINT]

    def active(self):
        return self.ui.GetForegroundWindow()

    def owner(self, window):
        pid = wintypes.DWORD()
        if window:
            self.ui.GetWindowThreadProcessId(window, ctypes.byref(pid))
        return pid.value

    def restore(self, window):
        self.ui.SetForegroundWindow(window)

    def under(self, x, y):
        return self.ui.WindowFromPoint(wintypes.POINT(x, y))


class FocusGuard:
    name = "desktop"

    def __init__(self, backend, focus=None):
        self.backend = backend
        self.focus = focus or WindowsFocus()
        self.target = None

    def capture(self):
        target = self.focus.active()
        owner = self.focus.owner(target)
        frame = self.backend.capture()
        if owner and owner != os.getpid() and self.focus.active() == target:
            self.target = (target, owner)
        elif owner != os.getpid():
            self.target = None
        return frame

    def execute(self, action, geometry):
        if action.kind == "wait":
            return self.backend.execute(action, geometry)
        f = self.focus
        if action.kind in {"type", "key"}:
            if not self.target:
                raise BackendError("Focus the destination app before sharing. Keyboard input was withheld.")
            hwnd, owner = self.target
            if f.owner(hwnd) != owner:
                raise BackendError("The original window closed. No keyboard input sent.")
            if f.owner(f.active()) == os.getpid():
                f.restore(hwnd)
            if f.active() != hwnd:
                raise BackendError("The active window changed. No keyboard input sent.")
        for x,y in (("x","y"), ("x1","y1"), ("x2","y2")):
            if x in action.args and y in action.args:
                point = geometry.to_screen(action.args[x], action.args[y])
                if f.owner(f.under(*point)) == os.getpid():
                    raise BackendError("Move the Lowgear panel away from the target. No input sent.")
        return self.backend.execute(action, geometry)
