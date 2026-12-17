"""Let physical input preempt the agent. No key values or motion logs are retained."""

from __future__ import annotations

import os
import sys
import time


class Handoff:
    def __init__(self, controls, desk_queue, focus, awaiting, *, motion=True):
        self.controls, self.queue, self.focus = controls, desk_queue, focus
        self.awaiting, self.motion = awaiting, motion
        self.anchor = None
        self.listeners = []
        self.closed = False

    def request(self):
        if self.closed or self.controls.paused.is_set():
            return
        self.controls.pause()
        self.queue.put(("takeover", self.controls))

    def pointer(self,x,y,*,injected=False,move=False):
        if self.closed or injected or self.controls.paused.is_set():
            return
        if self.focus.owner(self.focus.under(x,y)) == os.getpid():
            self.anchor = None
            return
        if move:
            # Moving toward the approval card must not dismiss that card.
            if not self.motion or self.awaiting():
                self.anchor = None
                return
            now = time.monotonic()
            if self.anchor is None or now-self.anchor[2] > .35:
                self.anchor = x,y,now
                return
            if (x-self.anchor[0])**2+(y-self.anchor[1])**2 < 18**2:
                return
        self.request()

    def keyboard(self, injected=False):
        if not self.closed and not injected and self.focus.owner(self.focus.active()) != os.getpid():
            self.request()

    def start(self):
        if sys.platform != "win32":
            return
        from pynput import mouse, keyboard

        def mouse_filter(msg, data):
            if msg in (0x200,0x201,0x204,0x207,0x20a,0x20b,0x20e):
                self.pointer(data.pt.x, data.pt.y, injected=bool(data.flags & 3), move=msg==0x200)
            return False  # ignore at the library layer, never suppress OS input

        def key_filter(msg,data):
            if msg in (0x100,0x104):
                self.keyboard(injected=bool(data.flags & 0x12))
            return False

        try:
            for listener in (mouse.Listener(win32_event_filter=mouse_filter),
                             keyboard.Listener(win32_event_filter=key_filter)):
                listener.start()
                self.listeners.append(listener)
        except Exception:
            self.close()
            raise

    def close(self):
        self.closed = True
        for listener in self.listeners:
            listener.stop()
        self.listeners.clear()


class Pointer:
    """A separate transparent, non-activating layer anchored at the UIA target."""

    def __init__(self, desk):
        self.d = desk
        self.win = None
        self.position = None
        self.generation = 0

    def show(self, point):
        if sys.platform != "win32":
            return
        import ctypes
        from ctypes import wintypes as w
        tk = self.d.tk
        if self.win is None:
            self.win = win = tk.Toplevel(self.d.root)
            win.withdraw()
            win.overrideredirect(True)
            key = "#fe00fc"
            win.attributes("-transparentcolor", key)
            self.surface = canvas = tk.Canvas(win, width=96, height=72, bg=key, highlightthickness=0)
            canvas.pack()
            canvas.create_oval(5,5,35,35,outline="#fff9ee",width=5)
            canvas.create_oval(5,5,35,35,outline="#c95731",width=3)
            canvas.create_polygon(20,20,48,32,36,36,32,48,fill="#bf512b",outline="#fffdf5",width=2)
            canvas.create_rectangle(32,46,92,66,fill="#292d28",outline="#fff4e0")
            canvas.create_text(62,56,text="Lowgear",fill="#fffaf4",font=(self.d.sans,-11,"bold"))
            win.update_idletasks()
            u = self.u = ctypes.WinDLL("user32",use_last_error=True)
            u.GetParent.restype = w.HWND
            u.GetParent.argtypes = [w.HWND]
            u.GetWindowLongW.argtypes = [w.HWND,ctypes.c_int]
            u.SetWindowLongW.argtypes = [w.HWND,ctypes.c_int,w.LONG]
            u.SetWindowPos.argtypes = [w.HWND,w.HWND,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int,w.UINT]
            u.ShowWindow.argtypes = [w.HWND,ctypes.c_int]
            self.handle = u.GetParent(win.winfo_id()) or win.winfo_id()
            style = u.GetWindowLongW(self.handle,-20)
            u.SetWindowLongW(self.handle,-20,style|0x80000|0x20|0x08000000|0x80)
        self.generation += 1
        current = self.generation
        x,y = point
        sx,sy = self.position or (x+38,y+25)
        def tick(i):
            if self.generation != current:
                return
            k = 1-(1-i/12)**3
            self.position = (round(sx+k*(x-sx)), round(sy+k*(y-sy)))
            a,b = self.position
            self.u.SetWindowPos(self.handle,-1,a-20,b-20,96,72,0x10|0x40)
            if i<12:
                self.win.after(16,tick,i+1)
        tick(0)

    def hide(self):
        self.generation += 1
        if self.win is not None:
            self.u.ShowWindow(self.handle,0)
