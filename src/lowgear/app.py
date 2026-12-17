"""The Lowgear control desk: a small Tkinter window around the same safe loop.

Nothing in this module runs until ``run_app()`` is called, so the CLI, tests,
and the offline demo never need a display. Tk is used from the standard library;
Pillow's ImageTk is imported only when the window opens.
"""

from __future__ import annotations

import json
import os
import queue
import sys
import threading
import time
import webbrowser
from pathlib import Path
from typing import Any

from PIL import Image

from .demo import run_demo
from .desk_settings import desk_runs
from .errors import LowgearError
from .hotkeys import GlobalHotkeys, parse_combo
from .loop import run_task
from .session import SessionControls
from .providers.openai_compatible import OpenAICompatibleProvider
from .tray import TrayController
from .voice import capture_voice_goal

PAPER = "#f3eee3"
CARD = "#fbf8f1"
INK = "#1f211d"
INK_SOFT = "#35372f"
MUTED = "#6e675b"
LINE = "#d8cebc"
LINE_STRONG = "#c7baa4"
AMBER = "#c47822"
AMBER_BRIGHT = "#e09a45"
AMBER_SOFT = "#f3e2c9"
GREEN = "#2f6b4f"
GREEN_SOFT = "#dfecdf"
RED = "#9e4034"
RED_SOFT = "#f2dcd7"
BLUE_SOFT = "#dde7ee"
BLUE = "#3d5a70"

_STATUS_STYLES = {
    "idle": (CARD, MUTED),
    "running": (AMBER_SOFT, "#8a4d10"),
    "awaiting": (AMBER_BRIGHT, INK),
    "ok": (GREEN_SOFT, GREEN),
    "info": (BLUE_SOFT, BLUE),
    "error": (RED_SOFT, RED),
}


def _action_title(data: dict[str, Any]) -> str:
    kind = str(data.get("action", "action"))
    if "x" in data and "y" in data:
        return f"{kind} at ({data['x']}, {data['y']})"
    if kind == "type":
        return "Type text" if not data.get("text_redacted") else "Type text (redacted)"
    if kind == "key":
        return f"Press {data.get('keys')}"
    if kind == "drag":
        return "Drag"
    if kind == "scroll":
        return f"Scroll {data.get('direction')}"
    if kind == "wait":
        return f"Wait {data.get('seconds')}s"
    if kind == "finish":
        return "Finish the run"
    return kind


class LowgearApp:
    def __init__(self, root, tk, image_tk, initial_goal: str = "", *,
                 integrations: bool = True, out_dir: Path | None = None) -> None:
        self.root = root
        self.integrations = integrations
        self.tk = tk
        self.image_tk = image_tk
        self.sans = "Segoe UI" if sys.platform.startswith("win") else "Helvetica"
        self.display = "Palatino Linotype" if sys.platform.startswith("win") else "Georgia"
        self.mono = "Consolas" if sys.platform.startswith("win") else "Courier New"

        self.queue: "queue.Queue[tuple]" = queue.Queue()
        self.stop_event = threading.Event()
        self.worker: threading.Thread | None = None
        self.running = False
        self.voice_busy = False
        self.confirm_holder: dict[str, Any] | None = None
        self.current_step = 0
        self.current_image: Image.Image | None = None
        self.preview_photo = None
        self.last_report: Path | None = None
        self.out_dir = out_dir or desk_runs()
        self.planner: OpenAICompatibleProvider | None = None
        self.settings_window = None
        self.demo_active = False
        self.pending_start = False
        self.task = ""
        self.panel = None
        self.controls = SessionControls()
        from .handoff import Pointer
        self.pointer = Pointer(self)
        self.handoff = None
        self.selection = ()
        self.current_scope = ()
        self.speech_lang = tk.StringVar(root, "cloud")
        self.local_voice = None
        self.guard_motion = tk.BooleanVar(root, True)
        self.pace = tk.StringVar(root, "balanced")
        self.instructions = tk.StringVar(root)
        self.voice_key = tk.StringVar(root)
        self._speech = {}

        self.goal_var = tk.StringVar(value=initial_goal)
        self.status_var = tk.StringVar(value="Idle")
        self.step_var = tk.StringVar(value="No proposal yet")
        self.title_var = tk.StringVar(value="Ready when you are")
        self.why_var = tk.StringVar(value="Start with Offline demo. For your own goal, choose Model setup, then Dry run.")
        self.policy_var = tk.StringVar(value="")
        self.preview_caption = tk.StringVar(value="No frame yet")
        self.mode_var = tk.StringVar(value="all")
        self.run_mode_var = tk.StringVar(value="drive")
        self.engine_var = tk.StringVar(value=os.environ.get("LOWGEAR_LIVE_ENGINE", "realtime"))
        self.model_var = tk.StringVar(value=self._model_hint())
        self._really_quit = False
        self._ptt_event: threading.Event | None = None

        root.title("Lowgear Control Desk")
        root.configure(bg=PAPER)
        root.geometry("1160x820")
        root.minsize(980, 700)
        root.protocol("WM_DELETE_WINDOW", self._on_close)

        self._build()
        self.hotkey: GlobalHotkeys | None = None
        self.tray = TrayController(lambda action: self.queue.put(("tray", action)))
        self.tray_ok = False
        if integrations:
            self._start_integrations()
        self._log("Offline demo uses a simulated desktop. No API key or network needed.")
        self._log(f"Reports: {self.out_dir}")
        root.after(70, self._poll)

    def _start_integrations(self) -> None:
        try:
            self.hotkey = GlobalHotkeys(
                on_escape=lambda: self.queue.put(("hotkey_stop",)),
                on_panel=lambda: self.queue.put(("panel",)),
                escape_window=1.0,
                ptt_combo=parse_combo(os.environ.get("LOWGEAR_PTT_HOTKEY")),
                on_ptt_start=lambda: self.queue.put(("ptt_start",)),
                on_ptt_stop=lambda: self.queue.put(("ptt_stop",)),
            )
            self.hotkey.start()
            self._log("Double-tap Esc to stop. Hold " + (os.environ.get("LOWGEAR_PTT_HOTKEY") or "ctrl+alt+space") + " to talk.")
        except Exception as exc:
            self.hotkey = None
            self._log(f"Global hotkeys unavailable: {exc}")
        self.tray_ok = self.tray.start()
        if self.tray_ok:
            self._log("Closing hides the window. Choose Quit Lowgear in the tray to exit.")

    def _model_hint(self) -> str:
        model = os.environ.get("LOWGEAR_MODEL", "").strip()
        return f"Model from environment: {model}" if model else "Offline demo ready    /    Model setup connects a vision planner for your own goals."

    # ---------- styling helpers ----------

    def _font(self, family: str, size: int, weight: str = "normal") -> tuple:
        return (family, size, weight)

    def _button(self, parent, text: str, command, kind: str = "outline", **kwargs):
        tk = self.tk
        styles = {
            "dark": dict(bg=INK, fg="#f8f2e6", activebackground="#33362d", activeforeground="#f8f2e6", disabledforeground="#7d8074"),
            "amber": dict(bg=AMBER_BRIGHT, fg=INK, activebackground="#eeab5c", activeforeground=INK, disabledforeground="#9a8a70"),
            "danger": dict(bg=RED, fg="#ffffff", activebackground="#7d322a", activeforeground="#ffffff", disabledforeground="#c9a49e"),
            "outline": dict(
                bg=CARD,
                fg=INK,
                activebackground="#efe7d8",
                activeforeground=INK,
                highlightbackground=LINE_STRONG,
                highlightthickness=1,
                disabledforeground="#b1a794",
            ),
        }
        style = styles.get(kind, styles["outline"])
        return tk.Button(
            parent,
            text=text,
            command=command,
            relief="flat",
            bd=0,
            highlightthickness=style.get("highlightthickness", 0),
            highlightbackground=style.get("highlightbackground", parent.cget("bg")),
            bg=style["bg"],
            fg=style["fg"],
            activebackground=style["activebackground"],
            activeforeground=style["activeforeground"],
            disabledforeground=style["disabledforeground"],
            font=self._font(self.sans, 10, "bold"),
            padx=14,
            pady=8,
            cursor="hand2",
            **kwargs,
        )

    def _card(self, parent) -> Any:
        tk = self.tk
        return tk.Frame(parent, bg=CARD, highlightbackground=LINE, highlightthickness=1)

    # ---------- layout ----------

    def _build(self) -> None:
        tk = self.tk
        root = self.root
        root.grid_rowconfigure(1, weight=1)
        root.grid_columnconfigure(0, weight=1)

        header = tk.Frame(root, bg=INK, padx=20, pady=12)
        header.grid(row=0, column=0, sticky="ew")
        header.grid_columnconfigure(1, weight=1)

        mark = tk.Canvas(header, width=30, height=30, bg=INK, highlightthickness=0)
        mark.grid(row=0, column=0, rowspan=2, padx=(0, 10))
        mark.create_rectangle(3, 3, 27, 27, fill="#f4eee1", outline="")
        mark.create_line(10, 8, 10, 22, fill=INK, width=2)
        mark.create_line(20, 8, 20, 22, fill=INK, width=2)
        mark.create_line(10, 15, 20, 15, fill=INK, width=2)
        mark.create_oval(17, 6, 23, 12, fill=AMBER, outline="")
        tk.Label(header, text="lowgear", bg=INK, fg="#f4eee1", font=self._font(self.sans, 17, "bold")).grid(row=0, column=1, sticky="w")
        tk.Label(header, text="CONTROL DESK", bg=INK, fg="#b8af9f", font=self._font(self.mono, 8, "bold")).grid(row=1, column=1, sticky="w")

        self.status_label = tk.Label(
            header,
            textvariable=self.status_var,
            bg=CARD,
            fg=MUTED,
            font=self._font(self.sans, 9, "bold"),
            padx=12,
            pady=5,
        )
        self.status_label.grid(row=0, column=2, rowspan=2, padx=(0, 12))

        self.settings_button = self._button(header, "Model setup", self.model_setup)
        self.settings_button.grid(row=0, column=3, rowspan=2, padx=(0, 12))
        self.stop_button = self._button(header, "STOP  ·  double Esc", self.emergency_stop, "danger")
        self.stop_button.grid(row=0, column=4, rowspan=2)
        self._button(header, "Mini", self.open_panel).grid(row=0, column=5, rowspan=2, padx=(8, 0))
        self.stop_button.configure(state="disabled")

        main = tk.Frame(root, bg=PAPER, padx=16, pady=14)
        main.grid(row=1, column=0, sticky="nsew")
        main.grid_rowconfigure(0, weight=1)
        main.grid_columnconfigure(0, weight=3, uniform="cols")
        main.grid_columnconfigure(1, weight=2, uniform="cols")

        left = tk.Frame(main, bg=PAPER)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        left.grid_columnconfigure(0, weight=1)
        left.grid_rowconfigure(1, weight=1)
        left.grid_rowconfigure(2, weight=0)
        right = tk.Frame(main, bg=PAPER)
        right.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(0, weight=1)

        # Goal card
        goal_card = self._card(left)
        goal_card.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        goal_inner = tk.Frame(goal_card, bg=CARD, padx=15, pady=12)
        goal_inner.pack(fill="x")
        tk.Label(goal_inner, text="GOAL", bg=CARD, fg=MUTED, font=self._font(self.mono, 8, "bold")).pack(anchor="w")
        entry_row = tk.Frame(goal_inner, bg=CARD)
        entry_row.pack(fill="x", pady=(4, 9))
        self.goal_entry = tk.Entry(
            entry_row,
            textvariable=self.goal_var,
            bg="#fffdf8",
            fg=INK,
            insertbackground=INK,
            relief="flat",
            highlightthickness=1,
            highlightbackground=LINE,
            highlightcolor=AMBER,
            font=self._font(self.sans, 12),
        )
        self.goal_entry.pack(side="left", fill="x", expand=True, ipady=7)
        self.speak_button = self._button(entry_row, "Speak goal", self.voice_goal, "outline")
        self.speak_button.pack(side="left", padx=(8, 0))

        controls = tk.Frame(goal_inner, bg=CARD)
        controls.pack(fill="x")
        self.demo_button = self._button(controls, "Offline demo", self.start_demo, "amber")
        self.demo_button.pack(side="left", padx=(0, 8))
        self.dry_button = self._button(controls, "Dry run", lambda: self.start_run(False), "outline")
        self.dry_button.pack(side="left")
        self.live_button = self._button(controls, "Go live", lambda: self.start_run(True), "dark")
        self.live_button.pack(side="left", padx=(8, 0))
        self.live_voice_button = self._button(controls, "Live voice", self.start_live_voice)
        self.live_voice_button.pack(side="left", padx=(8, 0))

        controls2 = tk.Frame(goal_inner, bg=CARD)
        controls2.pack(fill="x", pady=(8, 0))

        def add_menu(label_text, variable, values, first=False):
            tk.Label(controls2, text=label_text, bg=CARD, fg=MUTED, font=self._font(self.sans, 9)).pack(
                side="left", padx=(0 if first else 12, 4)
            )
            menu = tk.OptionMenu(controls2, variable, *values)
            menu.configure(
                bg=CARD, fg=INK, activebackground="#efe7d8", relief="flat",
                highlightthickness=1, highlightbackground=LINE_STRONG,
                font=self._font(self.sans, 9, "bold"), padx=6, pady=2, cursor="hand2",
            )
            menu["menu"].configure(bg=CARD, fg=INK, activebackground=AMBER_SOFT, font=self._font(self.sans, 9))
            menu.pack(side="left")
            return menu

        add_menu("Mode:", self.run_mode_var, ("drive", "background", "guide"), first=True)
        add_menu("Confirm:", self.mode_var, ("all", "risky", "none"))
        add_menu("Live engine:", self.engine_var, ("realtime", "fallback"))
        tk.Label(
            goal_inner,
            text="Offline demo uses a simulated screen. Dry run sends a real screen to your model without acting. Go live uses your mode and approval settings.",
            bg=CARD,
            fg=MUTED,
            font=self._font(self.sans, 8),
            justify="left",
            wraplength=465,
        ).pack(anchor="w", pady=(8, 0))

        # Preview card
        preview_card = self._card(left)
        preview_card.grid(row=1, column=0, sticky="nsew", pady=(0, 12))
        preview_inner = tk.Frame(preview_card, bg=CARD, padx=12, pady=10)
        preview_inner.pack(fill="both", expand=True)
        head = tk.Frame(preview_inner, bg=CARD)
        head.pack(fill="x", pady=(0, 6))
        tk.Label(head, text="SCREEN PREVIEW", bg=CARD, fg=MUTED, font=self._font(self.mono, 8, "bold")).pack(side="left")
        tk.Label(head, textvariable=self.preview_caption, bg=CARD, fg=MUTED, font=self._font(self.sans, 8)).pack(side="right")
        self.canvas = tk.Canvas(preview_inner, bg="#ded5c5", highlightthickness=0, height=300)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda _event: self._render_preview())

        # Log card
        log_card = self._card(left)
        log_card.grid(row=2, column=0, sticky="ew")
        log_inner = tk.Frame(log_card, bg=CARD, padx=12, pady=8)
        log_inner.pack(fill="x")
        tk.Label(log_inner, text="RUN LOG", bg=CARD, fg=MUTED, font=self._font(self.mono, 8, "bold")).pack(anchor="w", pady=(0, 3))
        self.log_text = tk.Text(
            log_inner,
            height=7,
            bg=CARD,
            fg=INK_SOFT,
            relief="flat",
            font=self._font(self.mono, 8),
            wrap="word",
            state="disabled",
            padx=2,
            pady=2,
            highlightthickness=0,
        )
        self.log_text.pack(fill="x")

        # Proposal card
        proposal_card = self._card(right)
        proposal_card.grid(row=0, column=0, sticky="nsew")
        pin = tk.Frame(proposal_card, bg=CARD, padx=17, pady=15)
        pin.pack(fill="both", expand=True)
        top = tk.Frame(pin, bg=CARD)
        top.pack(fill="x")
        tk.Label(top, text="PROPOSAL", bg=CARD, fg=MUTED, font=self._font(self.mono, 8, "bold")).pack(side="left")
        tk.Label(top, textvariable=self.step_var, bg=CARD, fg=MUTED, font=self._font(self.mono, 8)).pack(side="right")
        tk.Label(
            pin,
            textvariable=self.title_var,
            bg=CARD,
            fg=INK,
            font=self._font(self.display, 19, "bold"),
            justify="left",
            anchor="w",
            wraplength=370,
        ).pack(fill="x", pady=(9, 4))
        tk.Label(
            pin,
            textvariable=self.why_var,
            bg=CARD,
            fg=MUTED,
            font=self._font(self.sans, 10),
            justify="left",
            anchor="w",
            wraplength=370,
        ).pack(fill="x", pady=(0, 10))
        self.json_text = tk.Text(
            pin,
            height=7,
            bg=INK,
            fg="#e9d7b8",
            insertbackground="#e9d7b8",
            relief="flat",
            font=self._font(self.mono, 9),
            wrap="word",
            state="disabled",
            padx=10,
            pady=8,
            highlightthickness=0,
        )
        self.json_text.pack(fill="x")
        tk.Label(
            pin,
            textvariable=self.policy_var,
            bg=CARD,
            fg=AMBER,
            font=self._font(self.sans, 9, "bold"),
            justify="left",
            anchor="w",
            wraplength=370,
        ).pack(fill="x", pady=(10, 8))
        button_row = tk.Frame(pin, bg=CARD)
        button_row.pack(fill="x")
        self.approve_button = self._button(button_row, "Approve & act", self.approve, "amber")
        self.approve_button.pack(side="left")
        self.decline_button = self._button(button_row, "Decline", self.decline, "outline")
        self.decline_button.pack(side="left", padx=(8, 0))
        self.approve_button.configure(state="disabled")
        self.decline_button.configure(state="disabled")

        tk.Frame(pin, bg=LINE, height=1).pack(fill="x", pady=(16, 12))
        report_row = tk.Frame(pin, bg=CARD)
        report_row.pack(fill="x")
        self.report_button = self._button(report_row, "Open last report", self.open_report, "outline")
        self.report_button.pack(side="left")
        self.report_button.configure(state="disabled")
        tk.Label(
            pin,
            text="Not a sandbox. A click on Delete looks like any other click. Keep sensitive windows out of the task and read docs/safety.md before a live run.",
            bg=CARD,
            fg=MUTED,
            font=self._font(self.sans, 8),
            justify="left",
            wraplength=370,
        ).pack(fill="x", side="bottom", pady=(12, 0))

        tk.Label(
            root,
            textvariable=self.model_var,
            bg=PAPER,
            fg=MUTED,
            font=self._font(self.mono, 8),
            anchor="w",
            padx=18,
            pady=4,
        ).grid(row=2, column=0, sticky="ew")

    # ---------- UI state helpers ----------

    def _set_status(self, text: str, kind: str = "idle") -> None:
        self.status_var.set(text)
        bg, fg = _STATUS_STYLES.get(kind, _STATUS_STYLES["idle"])
        self.status_label.configure(bg=bg, fg=fg)

    def _log(self, text: str) -> None:
        stamp = time.strftime("%H:%M:%S")
        self.log_text.configure(state="normal")
        self.log_text.insert("end", f"{stamp}  {text}\n")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _clear_log(self) -> None:
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")

    def _set_json(self, text: str) -> None:
        self.json_text.configure(state="normal")
        self.json_text.delete("1.0", "end")
        self.json_text.insert("1.0", text)
        self.json_text.configure(state="disabled")

    def _set_proposal(self, step: str, title: str, why: str, payload: str, policy: str = "") -> None:
        self.step_var.set(step)
        self.title_var.set(title)
        self.why_var.set(why)
        self._set_json(payload)
        self.policy_var.set(policy)

    def _set_running(self, running: bool) -> None:
        self.running = running
        if not running:
            if self.handoff:
                self.handoff.close()
                self.handoff = None
            self.pointer.hide()
            self.local_voice = None
        elif (self.integrations and sys.platform == "win32" and self.task in {"plan","realtime","local"}
              and self.run_mode_var.get() in {"drive","background"}):
            from .handoff import Handoff
            from .target import WindowsFocus
            self.handoff = Handoff(self.controls,self.queue,WindowsFocus(),lambda: self.confirm_holder is not None,
                                   motion=self.guard_motion.get())
            try:
                self.handoff.start()
            except Exception as exc:
                self.stop_event.set()
                self.queue.put(("failed",f"Input takeover unavailable: {exc}"))
        if self.panel is not None and running:
            self.panel.reset()
        if not running:
            self.invalidate()
            self.controls.resume()
        state = "disabled" if running else "normal"
        self.demo_button.configure(state=state)
        self.settings_button.configure(state=state)
        self.dry_button.configure(state=state)
        self.live_button.configure(state=state)
        self.live_voice_button.configure(state="disabled" if running or self.voice_busy else "normal")
        self.goal_entry.configure(state=state)
        self.speak_button.configure(state="disabled" if running or self.voice_busy else "normal")
        self.stop_button.configure(state="normal" if running else "disabled")
        if running:
            self.approve_button.configure(state="disabled")
            self.decline_button.configure(state="disabled")
            self.report_button.configure(state="disabled")
        else:
            self.stop_button.configure(state="disabled")

    # ---------- preview ----------

    def _render_preview(self) -> None:
        canvas = self.canvas
        try:
            width = max(1, canvas.winfo_width())
            height = max(1, canvas.winfo_height())
        except Exception:
            return
        canvas.delete("all")
        if self.current_image is None:
            canvas.create_rectangle(12, 12, width - 12, height - 12, outline="#c9bba5", dash=(4, 4))
            canvas.create_text(
                width // 2,
                height // 2 - 8,
                text="Nothing observed yet",
                fill="#7c7465",
                font=self._font(self.display, 15, "bold"),
            )
            canvas.create_text(
                width // 2,
                height // 2 + 16,
                text="Choose Offline demo to try a simulated task.",
                fill="#8d8575",
                font=self._font(self.sans, 9),
            )
            return
        try:
            image = self.current_image.copy()
            image.thumbnail((max(1, width - 16), max(1, height - 16)), Image.Resampling.LANCZOS)
            self.preview_photo = self.image_tk.PhotoImage(image)
            canvas.create_image(width // 2, height // 2, image=self.preview_photo, anchor="center")
            canvas.create_rectangle(
                width // 2 - image.width // 2,
                height // 2 - image.height // 2,
                width // 2 + image.width // 2,
                height // 2 + image.height // 2,
                outline="#b9ab95",
            )
        except Exception:
            canvas.create_text(width // 2, height // 2, text="Preview unavailable", fill=MUTED, font=self._font(self.sans, 10))

    def _show_frame(self, image: Image.Image) -> None:
        self.current_image = image
        source = "simulated" if self.demo_active else "in memory only"
        self.preview_caption.set(f"Step {self.current_step} · {image.width} × {image.height} · {source}")
        self._render_preview()

    # ---------- run control ----------

    def open_panel(self):
        if self.panel is None:
            from .panel import Pocket

            self.panel = Pocket(self)
        self.panel.show(focus=not self.running)

    def _prepare(self, task):
        self.task = task
        self.current_scope = tuple(self.selection)
        self._text_only = bool(getattr(self.planner,"text_only",False))
        self._lang = self.speech_lang.get()
        self.controls = SessionControls(self.instructions.get(), self.pace.get())
        self._speech = self.speech_options()

    def speech_options(self):
        key = self.voice_key.get().strip()
        return {"api_key": key, "base_url": "https://api.openai.com/v1"} if key else {}

    def invalidate(self):
        self.pointer.hide()
        holder, self.confirm_holder = self.confirm_holder, None
        if holder is not None:
            holder["approved"] = False
            holder["event"].set()
        self.approve_button.configure(state="disabled")
        self.decline_button.configure(state="disabled")

    def correct(self, text):
        if not self.running or self.task not in {"plan", "realtime","local"} or not text.strip():
            return
        if self.task == "local" and self.local_voice and not self.local_voice.active.is_set():
            self.controls.resume()
            self.local_voice.inbox.put(text.strip())
            return
        self.controls.interrupt(text)
        self.invalidate()
        self.controls.resume()
        self._set_status("Replanning", "running")
        self.title_var.set("Updating the plan…")
        self.why_var.set("Your correction supersedes any pending step.")
        self._log("Updated the instructions. Discarding any outstanding proposal.")

    def model_setup(self) -> None:
        if self.running or self.voice_busy:
            return
        if self.settings_window is not None:
            self.settings_window.lift()
            return
        from .setup_dialog import show_setup

        show_setup(self)

    def start_demo(self) -> None:
        if self.running or self.pending_start or self.voice_busy or self.settings_window is not None:
            return
        self._prepare("demo")
        self.stop_event = threading.Event()
        self.demo_active = True
        self.current_image = None
        self.current_step = 0
        self.last_report = None
        self._clear_log()
        self._set_running(True)
        self._set_status("Offline demo", "running")
        self._set_proposal("demo", "Saving a sample note", "Simulated desktop only. Your goal and screen stay private.", "{}")
        self._log("Running a fixed example on a simulated desktop. No network or real input.")
        self.worker = threading.Thread(target=self._demo_worker, daemon=True)
        self.worker.start()

    def _demo_worker(self) -> None:
        def preview(obs):
            self.queue.put(("frame", obs.image.copy()))
            self.stop_event.wait(0.55)

        try:
            result = run_demo(
                out_dir=self.out_dir,
                on_event=lambda event: self.queue.put(("event", event)),
                on_observation=preview,
                stop_requested=self.stop_event.is_set,
            )
            self.queue.put(("finished", result, False))
        except Exception as exc:
            self.queue.put(("failed", str(exc)))

    def start_run(self, live: bool) -> None:
        if self.running or self.pending_start or self.voice_busy or self.settings_window is not None:
            return
        goal = self.goal_var.get().strip()
        if not goal:
            self._set_status("Add a goal", "error")
            self._log("Enter a goal first, or use Speak goal.")
            return
        try:
            provider = self.planner or OpenAICompatibleProvider.from_env()
        except LowgearError as exc:
            self._set_status("Needs model configuration", "error")
            self._log(str(exc))
            self.model_setup()
            return

        self._prepare("plan" if live else "preview")
        self.stop_event = threading.Event()
        self.confirm_holder = None
        self.current_image = None
        self.current_step = 0
        self.last_report = None
        self._clear_log()
        self._set_proposal(
            "running",
            "Looking at the screen…" if live else "Planning the first step…",
            "Reading selected controls…" if self._text_only else "Capturing the shared view…",
            "{}",
            "",
        )
        self.preview_caption.set("Waiting for the first frame…")
        self._render_preview()
        run_mode = self.run_mode_var.get() if live else "dry-run"
        confirm_mode = "none" if run_mode == "guide" else self.mode_var.get()
        self._set_running(True)
        if self.stop_event.is_set():
            return
        self._set_status("Running" if live else "Dry run", "running")
        self._log(("Live run" if live else "Dry run") + f" · mode={run_mode} · confirm={confirm_mode} · model={provider.model}")
        if live:
            self._log("Double-tap Esc anywhere, or press STOP, to stop before the next action.")
        self.worker = threading.Thread(
            target=self._with_automation,
            args=(self._worker,run_mode,goal,live,run_mode,confirm_mode,provider),
            daemon=True,
        )
        self.worker.start()

    def _with_automation(self, work, mode, *args):
        if sys.platform == "win32" and self.integrations and (mode == "background" or self.current_scope):
            try:
                from uiautomation import UIAutomationInitializerInThread
                with UIAutomationInitializerInThread():
                    work(*args)
            except Exception as exc:
                self.queue.put(("failed",f"Windows UI Automation unavailable: {exc}"))
        else:
            work(*args)

    def _backend_for_mode(self, run_mode: str):
        if self._text_only and (not self.current_scope or self.task == "realtime"):
            raise LowgearError("Controls only needs selected windows and a text or local voice task.")
        if self.current_scope:
            from .backends.workspace import Workspace
            from .backends.guide import GuideBackend
            from .overlay import TkGuideOverlay

            guide = None
            if run_mode == "guide":
                guide = GuideBackend(overlay=TkGuideOverlay(self.stop_event.is_set), on_stop=self.stop_event.set)
            return Workspace(self.current_scope, run_mode, guide=guide, text_only=self._text_only)
        if run_mode == "background":
            from .backends.accessibility import AccessibilityBackend

            return AccessibilityBackend()
        if run_mode == "guide":
            from .backends.guide import GuideBackend

            from .overlay import TkGuideOverlay

            return GuideBackend(overlay=TkGuideOverlay(self.stop_event.is_set), on_stop=self.stop_event.set)
        from .backends import load_desktop_backend

        backend = load_desktop_backend()
        if run_mode == "drive" and sys.platform == "win32":
            from .target import FocusGuard

            return FocusGuard(backend)
        return backend

    def _worker(self, goal: str, live: bool, run_mode: str, confirm_mode: str, provider) -> None:
        try:
            result = run_task(
                goal=goal,
                backend=self._backend_for_mode(run_mode),
                provider=provider,
                model=provider.model,
                live=live,
                confirm_mode=confirm_mode,
                run_mode=run_mode,
                max_steps=15,
                controls=self.controls,
                out_dir=self.out_dir,
                confirm=self._confirm if live and run_mode != "guide" else None,
                on_event=lambda event: self.queue.put(("event", event)),
                on_observation=lambda obs: self.queue.put(("frame", obs.image.copy(), obs.image_size)),
                stop_requested=self.stop_event.is_set,
            )
            self.queue.put(("finished", result, live))
        except Exception as exc:
            self.queue.put(("failed", str(exc)))

    # ---------- live voice ----------

    def start_live_voice(self) -> None:
        if self.running or self.pending_start or self.voice_busy or self.settings_window is not None:
            return
        engine = self.engine_var.get()
        if self.speech_lang.get() in {"en","zh"}:
            engine = "local"
        self._prepare(engine)
        run_mode = self.run_mode_var.get()
        confirm_mode = "none" if run_mode == "guide" else self.mode_var.get()
        self.stop_event = threading.Event()
        self.confirm_holder = None
        self.current_image = None
        self.last_report = None
        self._clear_log()
        self._set_proposal("live", "Live voice session", "Speak naturally. Say what you want done, or ask a question.", "{}", "")
        self._set_running(True)
        if self.stop_event.is_set():
            return
        self._set_status("Live voice", "running")
        self._log(f"Live voice · engine={engine} · mode={run_mode} · confirm={confirm_mode}")
        self._log("Press STOP or double-tap Esc to end the session.")
        self.worker = threading.Thread(target=self._with_automation, args=(self._live_voice_worker, run_mode, engine, run_mode, confirm_mode), daemon=True)
        self.worker.start()

    def _live_voice_worker(self, engine: str, run_mode: str, confirm_mode: str) -> None:
        try:
            if engine == "local":
                from .live.audio import MicStream
                from .live.local import LocalVoiceSession, recognizer
                from .tts import Speaker
                provider = self.planner or OpenAICompatibleProvider.from_env()
                backend = self._backend_for_mode(run_mode)
                decoder = recognizer(self._lang)
                if self.stop_event.is_set():
                    self.queue.put(("live_finished", "Stopped"))
                    return
                with MicStream(samplerate=16000,blocksize=640).open() as mic, Speaker() as speaker:
                    self.local_voice = LocalVoiceSession(
                        backend=backend,provider=provider,mode=run_mode,controls=self.controls,
                        mic=mic,speaker=speaker,lang=self._lang,decoder=decoder,
                        confirm=self._confirm,stop_requested=self.stop_event.is_set,
                        on_event=lambda event:self.queue.put(("event",event)),
                        on_observation=lambda obs:self.queue.put(("frame",obs.image.copy())),
                        out_dir=self.out_dir)
                    status = self.local_voice.run()
            elif engine == "realtime":
                from .live.audio import MicStream, PCMPlayer
                from .live.realtime import OpenAIRealtimeSession, RealtimeSettings
                from .policy import Policy

                mic = MicStream().open()
                player = PCMPlayer()
                try:
                    session = OpenAIRealtimeSession(
                        on_frame=lambda obs: self.queue.put(("frame", obs.image.copy())),
                        settings=RealtimeSettings(api_key=self._speech.get("api_key")),
                        controls=self.controls,
                        backend=self._backend_for_mode(run_mode),
                        policy=Policy(confirm_mode, run_mode=run_mode),
                        confirm=self._confirm,
                        on_event=lambda event: self.queue.put(("event", event)),
                        stop_requested=self.stop_event.is_set,
                        mic=mic,
                        player=player,
                    )
                    status = session.run()
                finally:
                    mic.close()
                    player.close()
            else:
                from .live.audio import record_utterance
                from .live.fallback import FallbackVoiceSession
                from .tts import Speaker
                from .voice import transcribe_wav

                provider = self.planner or OpenAICompatibleProvider.from_env()
                session = FallbackVoiceSession(
                    backend=self._backend_for_mode(run_mode),
                    provider=provider,
                    model=provider.model,
                    mode=run_mode,
                    confirm_mode=confirm_mode,
                    confirm=self._confirm,
                    on_event=lambda event: self.queue.put(("event", event)),
                    on_observation=lambda obs: self.queue.put(("frame", obs.image.copy(), obs.image_size)),
                    stop_requested=self.stop_event.is_set,
                    recorder=lambda: record_utterance(),
                    transcriber=lambda wav: transcribe_wav(wav, **self._speech),
                    speaker=Speaker(),
                    out_dir=self.out_dir,
                )
                status = session.run()
            self.queue.put(("live_finished", f"Live voice session ended: {status}"))
        except Exception as exc:
            self.queue.put(("failed", str(exc)))

    def _confirm(self, action, reason: str) -> bool:
        revision = self.controls.proposal
        if self.stop_event.is_set() or not self.controls.current(revision):
            return False
        preview = str(action.args.get("text") or action.reason or reason)
        holder: dict[str, Any] = {"event": threading.Event(), "approved": False,
                                  "action": action, "preview": preview, "revision": revision}
        self.confirm_holder = holder
        self.queue.put(("asking", reason, holder))
        while not holder["event"].wait(0.1):
            if self.stop_event.is_set() or not self.controls.current(revision):
                holder["approved"] = False
                holder["event"].set()
                break
        return bool(holder["approved"]) and self.controls.current(revision) and not self.stop_event.is_set()

    def approve(self) -> None:
        holder = self.confirm_holder
        if holder is None or holder["event"].is_set() or not self.controls.current(holder["revision"]):
            return
        holder["approved"] = True
        holder["event"].set()
        self.confirm_holder = None
        self.approve_button.configure(state="disabled")
        self.decline_button.configure(state="disabled")
        self.policy_var.set("Approved. Executing this step.")
        self._set_status("Running", "running")
        self._log("Approved the step.")

    def decline(self) -> None:
        holder = self.confirm_holder
        if holder is None or holder["event"].is_set():
            return
        holder["approved"] = False
        holder["event"].set()
        self.confirm_holder = None
        self.approve_button.configure(state="disabled")
        self.decline_button.configure(state="disabled")
        self.policy_var.set("Declined. No input was sent.")
        self._set_status("Declining", "error")
        self._log("Declined the step.")

    def emergency_stop(self) -> None:
        self.pointer.hide()
        if self.pending_start and self.panel is not None:
            self.panel.cancel()
            return
        if not self.running:
            self._log("Nothing is running.")
            return
        self.stop_event.set()
        holder = self.confirm_holder
        if holder is not None and not holder["event"].is_set():
            holder["approved"] = False
            holder["event"].set()
        self.confirm_holder = None
        self.approve_button.configure(state="disabled")
        self.decline_button.configure(state="disabled")
        self.stop_button.configure(state="disabled")
        self._set_status("Stopping…", "error")
        self.policy_var.set("Stop requested. No further action will be sent.")
        self._log("STOP requested. If a model request is in flight, Lowgear stops as soon as it returns; Ctrl+C in the terminal remains the hard interrupt.")

    def _voice_done(self, text: str) -> None:
        self.voice_busy = False
        if not self.running:
            self.speak_button.configure(state="normal")
            self.live_voice_button.configure(state="normal")
        self.goal_var.set(text)
        self._log(f"Voice goal: {text}")
        self._set_status("Goal ready", "idle")
        if self.panel is not None:
            self.panel.message = self.panel.final = ""
            self.panel.show()

    def voice_goal(self) -> None:
        if self.running or self.voice_busy:
            return
        self.voice_busy = True
        self.speak_button.configure(state="disabled")
        self._set_status("Listening…", "running")
        self._log("Recording 5 seconds from the microphone. Speak your goal now.")
        self._lang = self.speech_lang.get()
        self._speech = self.speech_options()
        threading.Thread(target=self._voice_worker, daemon=True).start()

    def _voice_worker(self) -> None:
        try:
            if self._lang in {"en","zh"}:
                from .voice import record_wav
                from .live.local import transcribe
                text = transcribe(record_wav(),self._lang)
            else:
                text = capture_voice_goal(5.0, **self._speech)
            self.queue.put(("voice_ok", text))
        except Exception as exc:
            self.queue.put(("voice_failed", str(exc)))

    def open_report(self) -> None:
        if self.last_report and self.last_report.is_file():
            webbrowser.open(self.last_report.resolve().as_uri())
        else:
            self._log("No report is available yet.")

    def _on_close(self) -> None:
        if getattr(self, "tray_ok", False) and not self._really_quit:
            try:
                self.root.withdraw()
            except Exception:
                pass
            return
        self.stop_event.set()
        holder = self.confirm_holder
        if holder is not None and not holder["event"].is_set():
            holder["approved"] = False
            holder["event"].set()
        if self._ptt_event is not None:
            self._ptt_event.set()
        if self.hotkey is not None:
            self.hotkey.stop()
        if getattr(self, "tray", None) is not None:
            self.tray.stop()
        self.root.destroy()

    def _tray_action(self, action: str) -> None:
        if action == "panel":
            self.open_panel()
        elif action == "open":
            if self.panel is not None:
                self.panel.win.withdraw()
            try:
                self.root.deiconify()
                self.root.lift()
                self.root.focus_force()
            except Exception:
                pass
        elif action == "stop":
            self.emergency_stop()
        elif action == "guide":
            self.run_mode_var.set("guide")
            if not self.running and self.goal_var.get().strip():
                self.start_run(True)
            else:
                self._log("Set a goal, then use Guide (or the tray Guide item).")
        elif action == "live":
            self.start_live_voice()
        elif action == "quit":
            self._really_quit = True
            self.emergency_stop()
            self._on_close()

    def _ptt_start(self) -> None:
        if self.running or self.pending_start or self.voice_busy or self.settings_window is not None:
            return
        self._speech = self.speech_options()
        self._lang = self.speech_lang.get()
        if self._lang == "cloud" and not self._speech and not os.getenv("LOWGEAR_API_KEY") and not os.getenv("LOWGEAR_BASE_URL"):
            if self.panel is not None:
                self.open_panel()
                if not self.panel.options:
                    self.panel.preferences()
                self.panel.final = ""
                self.panel.message = self.panel.t("Add a voice key in Options before recording.",
                                                  "请先在偏好中填写语音密钥，再按住说话。")
            self._set_status("Voice setup", "info")
            return
        if self.panel is not None and not self.panel.win.winfo_viewable() and not self.root.winfo_viewable():
            self.panel.show(focus=False)
        self.voice_busy = True
        self._ptt_event = threading.Event()
        self.speak_button.configure(state="disabled")
        self.live_voice_button.configure(state="disabled")
        self._set_status("Listening…", "running")
        self._log("Push-to-talk: recording. Release the keys to transcribe.")
        event = self._ptt_event
        threading.Thread(target=self._ptt_worker, args=(event,), daemon=True).start()

    def _ptt_stop(self) -> None:
        if self._ptt_event is not None:
            self._ptt_event.set()

    def _ptt_worker(self, event: threading.Event) -> None:
        try:
            from .voice import record_until_release, transcribe_wav

            wav = record_until_release(event)
            if self._lang in {"en","zh"}:
                from .live.local import transcribe
                text = transcribe(wav, self._lang)
            else:
                text = transcribe_wav(wav, **self._speech)
            self.queue.put(("voice_ok", text))
        except Exception as exc:
            self.queue.put(("voice_failed", str(exc)))

    # ---------- event pump ----------

    def _poll(self) -> None:
        try:
            while True:
                item = self.queue.get_nowait()
                self._handle(item)
        except queue.Empty:
            pass
        except Exception as exc:  # keep the window alive even if a handler fails
            self._log(f"UI error: {exc}")
        try:
            self.root.after(70, self._poll)
        except Exception:
            pass

    def _handle(self, item: tuple) -> None:
        tag = item[0]
        if tag == "event":
            self._handle_event(item[1])
            if self.panel is not None:
                self.panel.event(item[1])
        elif tag == "panel":
            self.open_panel()
        elif tag == "takeover" and self.running and item[1] is self.controls and self.controls.paused.is_set():
            self.invalidate()
            self._set_status("Your turn", "awaiting")
            if self.panel is not None:
                self.panel.message = self.panel.t("You have control. Resume when ready.", "你已接管，准备好后可继续。")
                self.panel.show(focus=False)
        elif tag == "speech_pack" and self.panel is not None:
            self.panel.pack_done(*item[1:])
        elif tag == "frame":
            self._show_frame(item[1])
        elif tag == "asking":
            if item[2] is self.confirm_holder and not item[2]["event"].is_set():
                self._handle_asking(item[1])
                if self.panel is not None and not self.root.winfo_viewable():
                    self.panel.show(focus=False)
        elif tag == "finished":
            self._handle_finished(item[1], item[2])
        elif tag == "failed":
            self._handle_failed(item[1])
        elif tag == "hotkey_stop":
            self.emergency_stop()
        elif tag == "voice_ok":
            self._voice_done(item[1])
        elif tag == "voice_failed":
            if self.panel is not None:
                self.panel.final = ""
                self.panel.message = str(item[1])
            self.voice_busy = False
            if not self.running:
                self.speak_button.configure(state="normal")
                self.live_voice_button.configure(state="normal")
            self._log("Voice input failed: " + item[1])
            self._set_status("Voice unavailable", "error")
        elif tag == "tray":
            self._tray_action(item[1])
        elif tag == "ptt_start":
            self._ptt_start()
        elif tag == "ptt_stop":
            self._ptt_stop()
        elif tag == "live_finished":
            self._set_running(False)
            if self.panel is not None:
                self.panel.final = item[1]
            self._set_status("Live session ended", "info")
            self._log(item[1])

    def _handle_event(self, event: dict[str, Any]) -> None:
        kind = event.get("type")
        step = event.get("step")
        if kind == "target" and self.running and not self.controls.paused.is_set() and not self.stop_event.is_set():
            self.pointer.show(event["point"])
        if kind in {"result","superseded","error","speech_started","run_end"}:
            self.pointer.hide()
        if kind == "observation":
            self.current_step = int(step or 0)
            self._log(f"Step {step}: observed {event.get('image_width')}×{event.get('image_height')} screenshot")
        elif kind == "action":
            if self.controls.paused.is_set():
                return
            action = event.get("action") or {}
            policy = event.get("policy") or {}
            self.step_var.set(f"step {step}")
            self.title_var.set(_action_title(action))
            self.why_var.set("“" + str(action.get("reason") or "No reason given.") + "”")
            self._set_json(json.dumps(action, indent=2, ensure_ascii=False))
            decision = policy.get("decision")
            if decision == "confirm":
                self.policy_var.set("Policy: needs your approval.")
            elif decision == "deny":
                self.policy_var.set("Policy: " + str(policy.get("reason") or "refused."))
            else:
                self.policy_var.set("Policy: " + str(policy.get("reason") or "allowed."))
            self._log(f"Proposed {_action_title(action).lower()}")
        elif kind == "confirmation":
            self._log("Approval gate: " + ("approved" if event.get("approved") else "not approved"))
        elif kind == "result":
            mark = "OK" if event.get("ok") else "Failed"
            self._log(f"{mark}: {event.get('output')}")
        elif kind == "error":
            self._log("Error: " + str(event.get("message")))
        elif kind == "run_end":
            self._log(f"Run ended: {event.get('status')} — {event.get('summary')}")
        elif kind == "user_text":
            self._log("You: " + str(event.get("text")))
        elif kind == "assistant_text":
            self._log("Lowgear: " + str(event.get("text")))
        elif kind == "listening":
            self._log("Listening…")
        elif kind == "turn_done":
            self._log(f"Turn {event.get('status')}: {event.get('summary')}")
        elif kind == "finish":
            self._log("Finished: " + str(event.get("summary")))
        elif kind == "speak":
            self._log("Speaking: " + str(event.get("text"))[:120])
        elif kind == "speech_started":
            if self.confirm_holder and not self.controls.current(self.confirm_holder["revision"]):
                self.invalidate()
            self._log("Speech detected (barge-in).")

    def _handle_asking(self, reason: str) -> None:
        if self.stop_event.is_set() or not self.running:
            return
        self.policy_var.set("Waiting for you · " + reason)
        if self.confirm_holder:
            self._set_json(json.dumps(self.confirm_holder["action"].to_dict(), ensure_ascii=False, indent=2))
        self.approve_button.configure(state="normal")
        self.decline_button.configure(state="normal")
        self._set_status("Awaiting approval", "awaiting")
        self._log("Waiting for your approval: choose Approve & act or Decline.")

    def _handle_finished(self, result, live: bool) -> None:
        self.confirm_holder = None
        demo, self.demo_active = self.demo_active, False
        self._set_running(False)
        status = result.status
        if self.panel is not None:
            self.panel.final = self.title_var.get() if status == "planned" and self.title_var.get() != "Finish the run" else result.summary
            self.panel.message = self.why_var.get() if status == "planned" else ""
        if status == "finished" and demo:
            self._set_status("Demo complete", "ok")
            self.title_var.set("Sample note saved")
            self.why_var.set("Open last report to see all four steps. Use Model setup when you want to try your own goal.")
            self.policy_var.set("Simulated desktop only. No network or real input.")
        elif status == "finished":
            self._set_status("Goal finished", "ok")
            self.title_var.set("Goal finished")
        elif status == "planned":
            self._set_status("Dry run complete", "info")
            self.policy_var.set("Proposed only — nothing was executed. Press Go live to act with approval.")
        elif status == "declined":
            self._set_status("Declined · stopped", "error")
        elif status == "interrupted":
            self._set_status("Stopped", "error")
        elif status == "max_steps":
            self._set_status("Step limit reached", "error")
        else:
            self._set_status("Run error", "error")
        self._log(f"Summary: {result.summary}")
        if result.run_dir:
            self._log(f"Trace: {result.run_dir / 'trace.jsonl'}")
        self.last_report = result.report_path
        if result.report_path:
            self.report_button.configure(state="normal")
            self._log(f"Report: {result.report_path}")

    def _handle_failed(self, message: str) -> None:
        if self.panel is not None:
            self.panel.final = ""
            self.panel.message = message
        self.demo_active = False
        self._set_running(False)
        self._set_status("Error", "error")
        self._log("Run could not start: " + message)
        self.policy_var.set("Run could not start.")


def run_app(initial_goal: str = "") -> int:
    """Open the control desk. Raises ``LowgearError`` if Tk is unavailable."""
    if sys.platform.startswith("win"):
        try:
            import ctypes

            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    try:
        import tkinter as tk
        from PIL import ImageTk
    except Exception as exc:
        raise LowgearError(
            "The control desk needs Tkinter and Pillow's ImageTk. Install a Python "
            f"build with Tk support. Underlying error: {exc}"
        ) from exc
    try:
        root = tk.Tk()
    except Exception as exc:
        raise LowgearError(f"Could not open a window on this display: {exc}") from exc
    # Layout is authored in pixels; keep Tk from applying a second DPI multiplier.
    try:
        root.tk.call("tk", "scaling", 1.0)
    except Exception:
        pass
    app = LowgearApp(root, tk, ImageTk, initial_goal=initial_goal)
    try:
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        width, height = min(1160, max(900, sw - 80)), min(820, max(680, sh - 100))
        x, y = max(0, (sw - width) // 2), max(0, (sh - height) // 2 - 20)
        root.geometry(f"{width}x{height}+{x}+{y}")
        root.minsize(min(960, width), min(680, height))
    except Exception:
        pass
    if os.getenv("LOWGEAR_START", "panel") != "desk":
        app.open_panel()
    root.mainloop()
    return 0
