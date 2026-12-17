"""Explicit window selection and capture. This module never reads a desktop bitmap."""

from __future__ import annotations

import ctypes as c
import os
from ctypes import wintypes as w
from dataclasses import dataclass

from PIL import Image

from .errors import BackendError


@dataclass(frozen=True)
class Window:
    hwnd: int
    pid: int
    thread: int
    kind: str
    title: str

    @property
    def identity(self):
        return self.hwnd, self.pid, self.thread, self.kind


class Windows:
    def __init__(self):
        self.u = u = c.WinDLL("user32", use_last_error=True)
        self.g = g = c.WinDLL("gdi32", use_last_error=True)
        for name in ("IsWindow", "IsWindowVisible", "IsIconic", "IsHungAppWindow"):
            getattr(u,name).argtypes = [w.HWND]
        u.GetWindowThreadProcessId.argtypes = [w.HWND, c.POINTER(w.DWORD)]
        u.GetWindowRect.argtypes = [w.HWND, c.POINTER(w.RECT)]
        for name in ("GetWindowTextW", "GetClassNameW"):
            getattr(u,name).argtypes = [w.HWND,w.LPWSTR,c.c_int]
        u.PrintWindow.argtypes = [w.HWND,w.HDC,w.UINT]
        g.CreateCompatibleDC.argtypes = [w.HDC]
        g.CreateCompatibleDC.restype = w.HDC
        g.CreateDIBSection.argtypes = [w.HDC,c.c_void_p,w.UINT,c.POINTER(c.c_void_p),w.HANDLE,w.DWORD]
        g.CreateDIBSection.restype = w.HANDLE
        g.SelectObject.argtypes = [w.HDC,w.HANDLE]
        g.SelectObject.restype = w.HANDLE
        g.DeleteObject.argtypes = [w.HANDLE]
        g.DeleteDC.argtypes = [w.HDC]

    def describe(self, hwnd):
        u = self.u
        if not hwnd or not u.IsWindow(hwnd) or not u.IsWindowVisible(hwnd) or u.IsIconic(hwnd):
            raise BackendError("Selected window closed or minimized. Restore it and select it again.")
        pid = w.DWORD()
        thread = u.GetWindowThreadProcessId(hwnd, c.byref(pid))
        if not thread or not pid.value or pid.value == os.getpid():
            raise BackendError("Choose an application other than Lowgear.")
        kind, title = c.create_unicode_buffer(256), c.create_unicode_buffer(512)
        if not u.GetClassNameW(hwnd,kind,256):
            raise BackendError("Cannot identify the selected application.")
        u.GetWindowTextW(hwnd,title,512)
        return Window(hwnd,pid.value,thread,kind.value,title.value)

    def choices(self):
        windows = []
        @c.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
        def visit(hwnd,_):
            try:
                win = self.describe(hwnd)
                if win.title.strip() and win.kind not in {"Progman","WorkerW","Shell_TrayWnd"}:
                    windows.append(win)
            except BackendError:
                pass
            return True
        self.u.EnumWindows(visit,0)
        return windows

    def check(self, window):
        if self.describe(window.hwnd).identity != window.identity or self.u.IsHungAppWindow(window.hwnd):
            raise BackendError("The selected app changed or stopped responding. Sharing stopped.")
        rect = w.RECT()
        if not self.u.GetWindowRect(window.hwnd,c.byref(rect)):
            raise BackendError("Could not locate the selected window.")
        return rect.left, rect.top, rect.right-rect.left, rect.bottom-rect.top

    def frame(self, window):
        # Render into a zero-filled DIB. A failed PrintWindow must never fall
        # back to BitBlt, ImageGrab.grab() or cropping an overlapping desktop.
        x,y,width,height = box = self.check(window)
        if min(width,height) < 2 or width*height > 20_000_000:
            raise BackendError("Resize the selected window before sharing.")
        g = self.g
        dc = g.CreateCompatibleDC(None)
        if not dc:
            raise BackendError("Could not allocate the private capture surface.")
        old = bmp = None
        try:
            import struct
            header = c.create_string_buffer(struct.pack("<IiiHHIIiiII",40,width,-height,1,32,0,0,0,0,0,0))
            ptr = c.c_void_p()
            bmp = g.CreateDIBSection(dc,header,0,c.byref(ptr),None,0)
            if not bmp or not ptr.value:
                raise BackendError("Could not create the window image.")
            old = g.SelectObject(dc,bmp)
            size = width*height*4
            c.memset(ptr,0,size)
            if not old or not self.u.PrintWindow(window.hwnd,dc,2):
                raise BackendError("This window does not support private capture. No desktop image was taken.")
            g.GdiFlush()
            if self.check(window) != box:
                raise BackendError("Window moved during capture. Retry after it stops moving.")
            frame = Image.frombytes("RGB",(width,height),c.string_at(ptr,size),"raw","BGRX")
            if not frame.getbbox():
                raise BackendError("The selected window returned a blank frame. Sharing stopped.")
            return frame, box
        finally:
            if old:
                g.SelectObject(dc,old)
            if bmp:
                g.DeleteObject(bmp)
            g.DeleteDC(dc)
