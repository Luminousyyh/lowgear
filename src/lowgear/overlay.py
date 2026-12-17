"""Click-through guide annotations for Windows, with a terminal fallback."""

from __future__ import annotations

import sys
from dataclasses import dataclass

from .actions import Action
from .backends.base import Geometry

TRANSPARENT_KEY = "#ff00fe"


@dataclass(frozen=True)
class Annotation:
    title: str
    detail: str
    points: tuple[tuple[int, int], ...] = ()
    ring: bool = True


def describe(action: Action, geometry: Geometry) -> Annotation:
    args = action.args
    kind = action.kind
    if kind in {"click", "double_click", "right_click", "scroll"}:
        x, y = geometry.to_screen(args["x"], args["y"])
        if kind == "click":
            title = "Click here"
        elif kind == "double_click":
            title = "Double-click here"
        elif kind == "right_click":
            title = "Right-click here"
        else:
            title = f"Scroll {args['direction']} here"
        return Annotation(title=title, detail=action.reason or title, points=((x, y),))
    if kind == "drag":
        x1, y1 = geometry.to_screen(args["x1"], args["y1"])
        x2, y2 = geometry.to_screen(args["x2"], args["y2"])
        return Annotation(title="Drag from one mark to the other", detail=action.reason or "Drag", points=((x1, y1), (x2, y2)))
    if kind == "type":
        text = args["text"]
        preview = text if len(text) <= 80 else text[:77] + "..."
        return Annotation(title="Type this yourself", detail=f"{preview}\n\n{action.reason}".strip(), ring=False)
    if kind == "key":
        return Annotation(title=f"Press {args['keys']}", detail=action.reason or "", ring=False)
    if kind == "wait":
        return Annotation(title=f"Wait {args.get('seconds', 0.5):g}s", detail=action.reason or "", ring=False)
    return Annotation(title=kind, detail=action.reason or "", ring=False)


class TkGuideOverlay:
    """Draw an annotation on a click-through fullscreen layer with a Next/Stop bar."""

    def __init__(self, stopped=None):
        self.stopped = stopped

    def show(self, action: Action, geometry: Geometry, reason: str = "") -> str:
        annotation = describe(action, geometry)
        if not sys.platform.startswith("win"):
            return self._terminal(annotation)
        try:
            import tkinter as tk
            import ctypes
        except Exception:
            return self._terminal(annotation)
        try:
            root = tk.Tk()
        except Exception:
            return self._terminal(annotation)
        root.withdraw()
        try:
            root.tk.call("tk", "scaling", 1.0)
        except Exception:
            pass
        screen_w, screen_h = root.winfo_screenwidth(), root.winfo_screenheight()
        result = {"value": "next"}
        overlay = tk.Toplevel(root)
        overlay.overrideredirect(True)
        overlay.geometry(f"{screen_w}x{screen_h}+0+0")
        overlay.configure(bg=TRANSPARENT_KEY)
        overlay.attributes("-topmost", True)
        if sys.platform.startswith("win"):
            try:
                overlay.attributes("-transparentcolor", TRANSPARENT_KEY)
            except Exception:
                pass
        canvas = tk.Canvas(overlay, width=screen_w, height=screen_h, bg=TRANSPARENT_KEY, highlightthickness=0)
        canvas.pack(fill="both", expand=True)
        amber = "#e09a45"
        ink = "#1f211d"
        cream = "#fff8ea"
        if annotation.points and annotation.ring:
            for index, (x, y) in enumerate(annotation.points):
                canvas.create_oval(x - 34, y - 34, x + 34, y + 34, outline=cream, width=8)
                canvas.create_oval(x - 30, y - 30, x + 30, y + 30, outline=amber, width=4)
                canvas.create_line(x - 46, y, x + 46, y, fill=amber, width=3)
                canvas.create_line(x, y - 46, x, y + 46, fill=amber, width=3)
                if len(annotation.points) > 1:
                    canvas.create_oval(x - 6, y - 6, x + 6, y + 6, fill=cream)
            if len(annotation.points) > 1:
                (x1, y1), (x2, y2) = annotation.points
                canvas.create_line(x1, y1, x2, y2, fill=amber, width=4, dash=(8, 5), arrow="last")
            tx, ty = annotation.points[0]
            box_x = min(max(12, tx + 44), screen_w - 360)
            box_y = min(max(70, ty - 66), screen_h - 120)
            canvas.create_rectangle(box_x, box_y, box_x + 330, box_y + 54, fill=ink, outline=amber, width=2)
            canvas.create_text(box_x + 14, box_y + 12, text=annotation.title, anchor="nw", fill=cream, font=("Segoe UI", 12, "bold"))
            canvas.create_text(box_x + 14, box_y + 34, text=(annotation.detail or "")[:70], anchor="nw", fill="#d8cfbd", font=("Segoe UI", 9))
        # always show an instruction card near the top
        card_w = min(720, screen_w - 40)
        cx = (screen_w - card_w) // 2
        canvas.create_rectangle(cx, 26, cx + card_w, 104, fill=ink, outline=amber, width=2)
        canvas.create_text(cx + 18, 40, text=annotation.title, anchor="nw", fill=cream, font=("Segoe UI", 14, "bold"))
        detail = (annotation.detail or "Follow this step yourself. Lowgear will not click or type.")[:110]
        canvas.create_text(cx + 18, 72, text=detail, anchor="nw", fill="#d8cfbd", font=("Segoe UI", 10))

        bar = tk.Toplevel(root)
        bar.overrideredirect(True)
        bar.attributes("-topmost", True)
        bar.configure(bg=ink)
        bar_w, bar_h = 430, 64
        bar.geometry(f"{bar_w}x{bar_h}+{(screen_w - bar_w) // 2}+{screen_h - bar_h - 36}")
        tk.Label(bar, text="GUIDE · no input sent", bg=ink, fg=amber, font=("Consolas", 9, "bold")).pack(side="left", padx=(14, 8))
        tk.Button(bar, text="Stop", command=lambda: finish("stop"), bg="#9e4034", fg="white", relief="flat", padx=12, pady=6, cursor="hand2").pack(side="right", padx=(6, 12))
        tk.Button(bar, text="Next  ⏎", command=lambda: finish("next"), bg=amber, fg=ink, relief="flat", padx=12, pady=6, cursor="hand2").pack(side="right")

        def finish(value: str) -> None:
            result["value"] = value
            try:
                bar.destroy()
                overlay.destroy()
                root.quit()
            except Exception:
                pass

        bar.bind("<Return>", lambda _e: finish("next"))
        bar.bind("<Escape>", lambda _e: finish("stop"))
        overlay.update_idletasks()
        if sys.platform.startswith("win"):
            try:
                hwnd = ctypes.windll.user32.GetParent(overlay.winfo_id()) or overlay.winfo_id()
                gwl_exstyle = -20
                style = ctypes.windll.user32.GetWindowLongW(hwnd, gwl_exstyle)
                ctypes.windll.user32.SetWindowLongW(hwnd, gwl_exstyle, style | 0x80000 | 0x20)
            except Exception:
                pass
        bar.update_idletasks()
        try:
            bar.focus_force()
        except Exception:
            pass
        def poll_stop():
            if self.stopped():
                finish("stop")
            else:
                root.after(75, poll_stop)

        if self.stopped:
            root.after(75, poll_stop)
        root.mainloop()
        try:
            root.destroy()
        except Exception:
            pass
        return result["value"]

    def _terminal(self, annotation: Annotation) -> str:
        print(f"\n[guide] {annotation.title}")
        if annotation.detail:
            print(f"        {annotation.detail}")
        if not sys.stdin.isatty():
            return "stop"
        try:
            answer = input("        Do it yourself, then press Enter for the next step (s = stop): ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            return "stop"
        return "stop" if answer == "s" else "next"
