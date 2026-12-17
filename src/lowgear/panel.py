"""A small, always-available task window. All widget work runs on Tk's thread."""

from __future__ import annotations

import locale
import math
import os
import sys
import time

from .app import CARD, GREEN, INK, LINE, MUTED, PAPER, RED

ACCENT = "#bd522b"
SOFT = "#f6e4d7"
DARK = "#292d28"


class Pocket:
    def __init__(self, desk):
        self.d = desk
        self.tk = tk = desk.tk
        self.win = w = tk.Toplevel(desk.root)
        w.withdraw()
        w.title("Lowgear")
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        w.configure(bg=LINE, padx=1, pady=1)
        w.protocol("WM_DELETE_WINDOW", self.fold)
        w.bind("<Escape>", lambda _: self.fold() if not desk.running else None)
        w.bind("<Control-d>", lambda _: self.mic())
        self.zh = os.getenv("LOWGEAR_LANG", locale.getlocale()[0] or "en").lower().startswith(("zh", "chinese"))
        self.mode = tk.StringVar(w, "dry-run")
        self.note = tk.StringVar(w)
        self.options = False
        self.folded = False
        self.lines = []
        self.last = None
        self.message = ""
        self.tick = 0
        self.count = None
        self.request = None
        self.final = ""
        self.downloading = False
        self._build()
        w.update_idletasks()
        w.geometry(f"+{max(0,w.winfo_screenwidth()-w.winfo_reqwidth()-32)}+38")
        w.after(80, self.refresh)

    def t(self, en, zh):
        return zh if self.zh else en

    def frame(self, parent, color=CARD, **kw):
        return self.tk.Frame(parent, bg=color, **kw)

    def label(self, parent, text="", size=10, fg=INK, bold=False, **kw):
        return self.tk.Label(parent, bg=parent["bg"], fg=fg, text=text, anchor="w",
                             font=(self.font, -round(1.36*size), "bold" if bold else "normal"), **kw)

    def button(self, parent, text, fn, bg=CARD, fg=INK, size=10, **kw):
        return self.tk.Button(parent, text=text, command=fn, bg=bg, fg=fg, relief="flat",
                              borderwidth=0, cursor="hand2", activebackground=SOFT,
                              activeforeground=INK, disabledforeground="#928e85",
                              highlightthickness=0, padx=8, pady=6,
                              font=(self.font, -round(1.32*size), "bold"), **kw)

    def _build(self):
        tk, d, t = self.tk, self.d, self.t
        self.font = "Microsoft YaHei UI" if self.zh and sys.platform == "win32" else self.d.sans
        self.top = top = self.frame(self.win, DARK, padx=9, pady=7)
        top.pack(fill="x")
        self.orb = tk.Canvas(top, height=32, width=34, bg=DARK, highlightthickness=0)
        self.orb.pack(side="left")
        logo = self.label(top, "Lowgear", 13, "#fff9ee", True)
        logo.pack(side="left", padx=(3, 9))
        self.state = self.label(top, size=10, fg="#ddddd3")
        self.state.pack(side="left")
        for item in (top, logo, self.orb, self.state):
            item.configure(cursor="fleur")
            item.bind("<ButtonPress-1>", self.start_drag)
            item.bind("<B1-Motion>", self.drag)
            item.bind("<Double-Button-1>", lambda _: self.fold())
        self.button(top, "×", self.close, DARK, "#eeeade", 13).pack(side="right")
        self.fold_btn = self.button(top, "−", self.fold, DARK, "#eeeade", 12)
        self.fold_btn.pack(side="right")
        self.stop = self.button(top, t("Stop", "停止"), self.cancel, RED, "white")
        self.lang = self.button(top, t("中", "EN"), self.language, DARK, "#eeeade")
        self.body = body = self.frame(self.win, padx=15, pady=12)
        body.pack(fill="both", expand=True)
        share = self.frame(body)
        share.pack(fill="x",pady=(0,8))
        self.scope = self.button(share,"",self.choose,CARD,GREEN)
        self.scope.pack(side="left")
        self.route = self.label(share,fg=MUTED,size=9)
        self.route.pack(side="right")
        self.modes = {}
        row = self.frame(body, PAPER, padx=3, pady=3)
        row.pack(fill="x")
        for i, (key, title) in enumerate([
                ("dry-run", t("Preview", "预览")), ("guide", t("Guide", "引导")),
                ("background", t("Agent cursor", "独立光标")), ("drive", t("Drive", "操作"))]):
            btn = self.button(row, title, lambda k=key: self.pick(k), size=10, width=11)
            btn.grid(row=0, column=i, sticky="ew")
            row.grid_columnconfigure(i, weight=1, uniform="mode")
            self.modes[key] = btn
        self.hint = self.label(body, size=10, fg=MUTED, wraplength=393, justify="left")
        self.hint.pack(fill="x", pady=(10, 8))
        self.input_box = box = self.frame(body, "white", padx=8, pady=7,
                                         highlightbackground=LINE, highlightthickness=1)
        box.pack(fill="x")
        self.entry = tk.Entry(box, textvariable=d.goal_var, font=(self.font, -17), fg=INK,
                              width=20, relief="flat", bg="white", insertbackground=ACCENT)
        self.entry.bind("<Return>", lambda _: self.send())
        self.go = self.button(box, t("Ask  ↗", "开始  ↗"), self.send, DARK, "white", 11)
        self.go.pack(side="right")
        self.entry.pack(side="left", fill="x", expand=True, padx=(4, 10))
        self.placeholder = self.label(box, t("Ask Lowgear to do something…", "想让 Lowgear 帮你做什么？"), 12, MUTED)
        self.placeholder.bind("<Button-1>", lambda _: self.entry.focus_set())
        self.entry.bind("<FocusIn>", lambda _: self.placeholder.place_forget())
        self.row = row = self.frame(body)
        row.pack(fill="x", pady=(8, 0))
        self.talk = self.button(row, t("Hold to talk", "按住说话"), None, SOFT, ACCENT)
        self.talk.bind("<ButtonPress-1>", self.listen)
        self.talk.bind("<ButtonRelease-1>", lambda _: d._ptt_stop())
        self.talk.bind("<KeyPress-space>", self.listen)
        self.talk.bind("<KeyRelease-space>", lambda _: d._ptt_stop())
        self.live = self.button(row, t("Live voice", "实时语音"), self.voice)
        self.pause = self.button(row, "", self.toggle_pause, PAPER)
        self.mute = self.button(row, "", self.mic, PAPER)
        self.prefs = self.button(row, t("Options", "偏好"), self.preferences, CARD, MUTED)
        self.prefs.pack(side="right")
        self.setup = self.button(row, t("Model", "模型"), d.model_setup, CARD, GREEN)
        self.setup.pack(side="right")
        self.extra = extra = self.frame(body, PAPER, padx=10, pady=10)
        self.label(extra, t("Pace between actions", "操作节奏"), bold=True).pack(fill="x")
        bar = self.frame(extra, PAPER)
        bar.pack(fill="x", pady=(2, 7))
        for key, text in (("deliberate", t("Slow", "慢速")), ("balanced", t("Balanced", "均衡")),
                          ("fast", t("Fast", "快速"))):
            tk.Radiobutton(bar, text=text, value=key, variable=d.pace, bg=PAPER, fg=INK,
                           font=(self.font, -14), activebackground=PAPER).pack(side="left", expand=True)
        for title, var, secret in [
                (t("Instructions for this session", "本次打开期间的偏好指令"), d.instructions, False),
                (t("OpenAI voice key  ·  optional, in memory only", "OpenAI 语音密钥  ·  可选，仅本次有效"), d.voice_key, True)]:
            self.label(extra, title, fg=MUTED).pack(fill="x")
            tk.Entry(extra, textvariable=var, show="*" if secret else "", relief="flat", bg="white",
                     font=(self.font, -15), exportselection=False).pack(fill="x", ipady=5, pady=(3, 6))
        bar = self.frame(extra,PAPER)
        bar.pack(fill="x")
        for lang, title in (("cloud",t("Cloud","云端语音")), ("en","Local EN"), ("zh","本地中文")):
            tk.Radiobutton(bar,text=title,variable=d.speech_lang,value=lang,bg=PAPER,fg=INK,
                           font=(self.font,-13),command=self.update_voice).pack(side="left",expand=True)
        self.install = self.button(extra,"",self.download,CARD,GREEN)
        self.install.pack(fill="x",pady=(4,2))
        tk.Checkbutton(extra,variable=d.guard_motion,text=t("Pause on mouse movement","移动鼠标自动接管"),
                       font=(self.font,-13),bg=PAPER,fg=INK).pack(anchor="w")
        self.update_voice()
        self.card = card = self.frame(body, "#f1efe5", padx=11, pady=10)
        self.transfer = self.label(card,fg=GREEN,bold=True,wraplength=365,justify="left")
        self.preview = self.label(card)
        self.review = tk.Text(card, height=5, width=35, wrap="word", relief="flat", bg="white", fg=INK,
                              font=(self.font, -14), padx=6, pady=4)
        self.detail = self.label(card, bold=True, size=11, wraplength=374, justify="left")
        self.detail.pack(fill="x")
        self.sub = self.label(card, size=10, fg=MUTED, wraplength=374, justify="left")
        self.sub.pack(fill="x", pady=(4, 0))
        self.gate = gate = self.frame(card, card["bg"])
        self.allow = self.button(gate, t("Approve once", "仅允许这一步"), d.approve, GREEN, "white")
        self.allow.pack(side="right")
        self.button(gate, t("Decline", "拒绝"), d.decline, CARD, RED).pack(side="right", padx=6)
        self.foot = foot = self.frame(body, pady=1)
        foot.pack(fill="x", pady=(10, 0))
        self.demo = self.button(foot, t("Offline demo", "离线体验"), d.start_demo, PAPER)
        self.demo.pack(side="left")
        self.report = self.button(foot, t("Report", "报告"), d.open_report, CARD, GREEN)
        self.button(foot, t("Control desk  ↗", "完整控制台  ↗"), self.desk, CARD, MUTED).pack(side="right")
        self.keyhint = self.label(body, size=9, fg=MUTED)
        self.keyhint.pack(fill="x", pady=(7, 0))
        self.pick(self.mode.get())

    def choose(self):
        if sys.platform == "win32":
            from .choose_window import choose
            choose(self)

    def update_voice(self):
        from .live.local import pack_path
        lang = self.d.speech_lang.get()
        if self.downloading:
            msg = self.t("Downloading speech pack…","正在下载语音包…")
        elif lang == "cloud":
            msg = self.t("Voice goes to the speech provider.","语音将发送到语音服务商。")
        elif pack_path(lang).is_dir():
            msg = self.t("Speech pack ready · on device","语音包已就绪 · 本机识别")
        else:
            self.install.configure(text=self.t("Download speech pack · ~42 MB","下载语音包 · 约 42 MB"),state="normal")
            return
        self.install.configure(text=msg,state="disabled",disabledforeground=GREEN)

    def download(self):
        import threading
        from .live.local import download_pack
        lang = self.d.speech_lang.get()
        if self.downloading or lang == "cloud":
            return
        self.downloading = True
        self.update_voice()
        def work():
            try:
                download_pack(lang)
                self.d.queue.put(("speech_pack",None))
            except Exception as exc:
                self.d.queue.put(("speech_pack",str(exc)))
        threading.Thread(target=work,daemon=True).start()

    def pack_done(self,error):
        self.downloading = False
        self.update_voice()
        if error:
            from tkinter import messagebox
            messagebox.showerror("Lowgear",error,parent=self.win)

    def language(self):
        self.zh = not self.zh
        for child in self.win.winfo_children():
            child.destroy()
        self.options = self.folded = False
        self.last = None
        self._build()

    def pick(self, mode):
        if self.d.selection and mode == "drive":
            self.message = self.t("Use Agent cursor in a private task. Drive requires the entire display.",
                                  "请用独立光标操作选定窗口。操作模式需要共享整个主屏。")
            return
        if not self.d.running and self.count is None:
            self.mode.set(mode)
            self.final = self.message = ""
        self.last = None
        self.render()

    def start_drag(self, e):
        self.anchor = (e.x_root - self.win.winfo_x(), e.y_root - self.win.winfo_y())

    def drag(self, e):
        x, y = e.x_root-self.anchor[0], e.y_root-self.anchor[1]
        x = max(0, min(self.win.winfo_screenwidth()-self.win.winfo_width(), x))
        y = max(0, min(self.win.winfo_screenheight()-self.win.winfo_height(), y))
        self.win.geometry(f"+{x}+{y}")

    def fold(self):
        self.folded = not self.folded
        if self.folded:
            self.body.pack_forget()
        else:
            self.body.pack(fill="both", expand=True)
        self.fold_btn.configure(text="+" if self.folded else "−")
        self.fit()

    def fit(self):
        self.win.update_idletasks()
        x = max(0, min(self.win.winfo_x(), self.win.winfo_screenwidth()-self.win.winfo_reqwidth()-12))
        y = max(0, min(self.win.winfo_y(), self.win.winfo_screenheight()-self.win.winfo_reqheight()-48))
        self.win.geometry(f"+{x}+{y}")

    def show(self, focus=True):
        if self.d.running:
            if self.d.demo_active or self.d.task == "preview":
                self.mode.set("dry-run")
            else:
                self.mode.set(self.d.run_mode_var.get())
        self.render()
        if self.d.settings_window is not None:
            self.d.settings_window.lift()
            return
        self.d.root.withdraw()
        if self.folded:
            self.fold()
        self.win.deiconify()
        self.win.lift()
        self.fit()
        if focus:
            self.entry.focus_force()

    def close(self):
        if self.d.running or self.count is not None:
            self.cancel()
            return
        if self.d.voice_busy:
            self.d._ptt_stop()
            return
        self.win.withdraw()
        self.d._on_close()

    def desk(self):
        if self.count is not None:
            self.cancel()
        self.win.withdraw()
        self.d._tray_action("open")

    def preferences(self):
        self.options = not self.options
        if self.options:
            self.final = self.message = ""
            self.card.pack_forget()
            self.extra.pack(fill="x", after=self.row, pady=(8, 0))
        else:
            self.extra.pack_forget()
        self.fit()

    def listen(self, _):
        if not self.d.running and self.count is None:
            self.d._ptt_start()

    def toggle_pause(self):
        d = self.d
        if d.controls.paused.is_set():
            if d.task == "realtime":
                d.controls.interrupt("Resume with a fresh observation. Check the task again.")
            d.controls.resume()
            self.message = ""
            d._set_status("Running", "running")
        else:
            d.controls.pause()
            d.invalidate()
            d._set_status("Paused", "awaiting")

    def mic(self):
        if self.d.running and self.d.task in {"realtime","local"}:
            mute = self.d.controls.muted
            mute.clear() if mute.is_set() else mute.set()

    def send(self):
        d = self.d
        if self.count is not None or d.voice_busy or d.settings_window:
            return
        if d.running:
            if self.note.get().strip() and d.task in {"plan", "realtime","local"} and not d.stop_event.is_set():
                d.correct(self.note.get())
                self.note.set("")
            return
        if not d.goal_var.get().strip():
            self.message = self.t("Type a task or hold to talk.", "请输入任务，或按住说话。")
            self.entry.focus_set()
            return
        if not d.planner and not os.getenv("LOWGEAR_MODEL", "").strip():
            d.model_setup()
            return
        self.schedule("plan")

    def voice(self):
        from tkinter import messagebox

        d = self.d
        if d.running or d.voice_busy or d.settings_window or self.count is not None:
            return
        if self.mode.get() == "dry-run":
            self.pick("background" if d.selection else "guide")
        local = d.speech_lang.get() != "cloud"
        if local:
            from .live.local import pack_path
            if not pack_path(d.speech_lang.get()).is_dir():
                if not self.options:
                    self.preferences()
                return
            if not d.planner and not os.getenv("LOWGEAR_MODEL","").strip():
                d.model_setup()
                return
        if not local and not d.voice_key.get().strip() and not any(os.getenv(name) for name in
                ("OPENAI_API_KEY", "LOWGEAR_REALTIME_API_KEY", "LOWGEAR_REALTIME_URL")):
            if not self.options:
                self.preferences()
            self.message = self.t("Add a voice key below to start a live session.", "请在偏好里填写语音密钥。")
            return
        mode = self.modes[self.mode.get()]["text"]
        info = (self.t("On-device microphone recognition. The selected planner receives the transcript and shared data.",
                       "本机识别麦克风语音，任务模型将收到转写文字和所选共享内容。") if local else
                self.t("Send microphone audio and the shared view to the realtime provider. Usage may be billed.",
                       "将麦克风和共享内容发送给实时语音服务商，可能产生费用。"))
        if messagebox.askokcancel(self.t("Start live voice?", "开启实时语音？") + "  ·  " + mode,
                info+"\n\n"+self.scope["text"]+self.t("  ·  up to 10 minutes","  ·  最长 10 分钟"),
                parent=self.win, default="cancel"):
            self.schedule("realtime")

    def schedule(self, request):
        if getattr(self.d.planner,"text_only",False):
            if not self.d.selection:
                self.choose()
                return
            if self.mode.get() not in {"dry-run","background"} or (request=="realtime" and self.d.speech_lang.get()=="cloud"):
                self.message = self.t("Controls only needs Preview or Agent cursor and local speech.",
                                      "纯控件模式支持预览、后台和本地语音。")
                return
        if self.mode.get()=="guide" and len(self.d.selection)>1:
            self.message = self.t("Use Guide with one selected window.","引导模式只支持一个窗口。")
            return
        if self.options:
            self.preferences()
        self.final = self.message = ""
        self.d.current_image = None
        self.request = request
        self.count = time.monotonic() + 3
        self.d.pending_start = True
        self.render()

    def launch(self):
        d = self.d
        self.count = None
        d.pending_start = False
        if d.running or d.voice_busy or d.settings_window:
            return
        mode = self.mode.get()
        d.mode_var.set("all")
        if mode != "dry-run":
            d.run_mode_var.set(mode)
        if self.request == "realtime":
            d.engine_var.set("realtime")
            d.start_live_voice()
        else:
            d.start_run(mode != "dry-run")

    def cancel(self):
        if self.count is not None:
            self.count = None
            self.d.pending_start = False
            self.message = self.t("Cancelled before sharing your screen.", "已取消，未共享屏幕。")
        else:
            self.d.emergency_stop()
        self.render()

    def event(self, ev):
        kind = ev.get("type")
        if kind == "action":
            self.lines.append(self.d.title_var.get())
        if kind == "target":
            self.transfer.configure(text=ev.get("label",""))
        if kind in {"assistant_text", "finish", "error", "user_text","partial","turn_done"}:
            self.message = ev.get("message") or ev.get("summary") or ev.get("text", "")
        if kind == "superseded":
            self.message = self.t("Previous step discarded.", "已撤销旧方案。")

    def reset(self):
        self.lines.clear()
        self.transfer.configure(text="")
        self.note.set("")
        self.message = self.final = ""
        if self.options:
            self.preferences()

    def animate(self):
        c, d = self.orb, self.d
        c.delete("all")
        pulse = math.sin(self.tick*.36)
        active = d.running or d.voice_busy or self.count is not None
        amber = d.confirm_holder is not None or d.controls.paused.is_set()
        color = "#efb754" if amber else "#a9d9b1" if d.voice_busy else "#f58a59"
        if active:
            r = 13+2*pulse
            c.create_oval(17-r,16-r,17+r,16+r,outline=color)
        y = 16 + (pulse*1.6 if active else 0)
        c.create_oval(7,y-10,27,y+10,fill=color,outline="")
        for x in (14,20):
            h = .35 if self.tick % 53 < 2 else 2
            c.create_line(x,y-h,x,y+h,width=2,fill=DARK)

    def refresh(self):
        self.win.after(80, self.refresh)
        self.tick += 1
        if self.count is not None and time.monotonic() >= self.count:
            self.launch()
        if self.win.state() != "withdrawn":
            self.animate()
            self.render()

    def render(self):
        d, t, mode = self.d, self.t, self.mode.get()
        active = d.running
        busy = active or self.count is not None or d.voice_busy
        edit = active and d.task in {"plan", "realtime","local"} and not d.stop_event.is_set()
        control = d.controls
        paused, muted = control.paused.is_set(), control.muted.is_set()
        remaining = math.ceil(self.count-time.monotonic()) if self.count is not None else 0
        asking = d.confirm_holder and not d.confirm_holder["event"].is_set()
        var = self.note if edit else d.goal_var
        stamp = (remaining, self.count is not None, d.status_var.get(), d.current_step, d.title_var.get(),
                 d.why_var.get(), active, d.task, bool(asking), edit, paused, muted, mode, self.message, self.final,
                 bool(var.get()), self.win.focus_displayof() == self.entry, len(self.lines), d.voice_busy,
                 d.last_report, d.stop_event.is_set(), id(d.current_image), d.model_var.get(),d.selection,d.speech_lang.get())
        if stamp == self.last:
            return
        self.last = stamp
        only = getattr(d.planner,"text_only",False)
        label = t("Entire display","整个主屏")
        if d.selection:
            label = (t("Window","单窗口") if len(d.selection)==1 else t("Pair","双窗口"))+" · "+ " + ".join(
                item.title[:12] for item in d.selection)
        self.scope.configure(text=label+"  ▾",fg=GREEN if d.selection else ACCENT,
                             state="disabled" if busy or sys.platform!="win32" else "normal")
        if only and getattr(d.planner,"base_url","") == "On device":
            route_name = "Qwen" if "qwen" in d.planner.model.lower() else "GGUF"
        else:
            route_name = t("Controls","仅控件") if only else t("Vision","视觉")
        self.route.configure(text=route_name+
                             " · "+("Vosk" if d.speech_lang.get()!="cloud" else t("Cloud voice","云端语音")))
        status = d.status_var.get()
        if self.zh:
            status = {"Idle":"就绪","Offline demo":"离线体验","Demo complete":"体验完成","Dry run":"正在预览",
                      "Goal finished":"完成","Stopped":"已停止","Declined · stopped":"已拒绝","Paused":"已暂停",
                      "Awaiting approval":"等待确认","Running":"执行中","Live voice":"实时语音","Listening…":"正在聆听",
                      "Goal ready":"语音已转写","Dry run complete":"预览完成","Model selected":"模型已选择",
                      "Voice unavailable":"语音不可用","Stopping…":"正在停止","Error":"出错","Run error":"执行失败"}.get(status, status)
        self.state.configure(text=(f"{remaining} s" if self.count is not None else status)[:22])
        self.lang.pack_forget()
        self.stop.pack_forget()
        if active or self.count is not None:
            self.stop.pack(side="right", padx=5)
        elif not d.voice_busy:
            self.lang.pack(side="right")
        for key, btn in self.modes.items():
            chosen = key == mode
            btn.configure(bg=DARK if chosen else PAPER, fg="white" if chosen else MUTED,
                          state="disabled" if busy else "normal", disabledforeground="white" if chosen else MUTED)
        prompt = {"dry-run": t("Share one screen and preview the next step. No clicks.", "发送主屏截图，预览下一步，不操作电脑。"),
                  "guide": t("Share your screen. Follow the marks and click yourself.", "共享主屏，跟着标记自己操作。"),
                  "background": t("Share screen and app controls. Approve each step on Windows.", "共享主屏与窗口控件，逐步确认。仅限 Windows。"),
                  "drive": t("Share your screen. Approve each mouse or keyboard action.", "共享主屏，每次鼠标或键盘操作都需你确认。")}[mode]
        if d.selection:
            prompt = t("Only the selected controls will be read. No image is sent.","仅共享所选窗口的控件文字，不发送图片。") if only else t(
                "Only the selected windows are shared. Agent cursor leaves your mouse free.",
                "只共享选定窗口。独立光标模式不占用你的鼠标。")
        elif only:
            prompt = t("Select a window above for controls-only tasks.","请先在上方选择要读取控件的窗口。")
        if self.count is not None:
            prompt = t(f"Check the sharing scope. Starting in {remaining} s.", f"请检查上方共享范围，{remaining} 秒后开始。")
        elif d.demo_active:
            prompt = t("Practising on a simulated desktop. No network or real input.", "正在模拟桌面中体验。无需联网，不操作真实桌面。")
        elif paused:
            prompt = t("You have control. Resume to look again.", "你已接管，点击继续重新观察。")
        elif edit:
            prompt = t("Change direction at any time. Enter sends an update.", "随时补充要求，按回车发送并撤销尚未执行的旧步骤。")
        elif d.voice_busy:
            prompt = t("Listening. Release to transcribe and review.", "正在聆听。松开后转写，可编辑再发送。")
        self.hint.configure(text=prompt)
        self.entry.configure(textvariable=var, state="normal" if edit or not busy else "disabled")
        self.placeholder.place_forget()
        if not var.get() and self.win.focus_displayof() != self.entry and (edit or not busy):
            self.placeholder.configure(text=t("Change the plan…", "补充或修改要求…") if edit else
                                       t("Ask Lowgear to do something…", "想让 Lowgear 帮你做什么？"))
            self.placeholder.place(x=4, rely=.5, anchor="w")
        self.go.configure(text=t("Update", "纠正") if edit else t("Start  ↗", "开始  ↗"),
                          state="normal" if edit or not busy else "disabled")
        for btn in (self.demo, self.prefs, self.setup):
            btn.configure(state="disabled" if busy else "normal")
        for btn in (self.talk, self.live, self.pause, self.mute):
            btn.pack_forget()
        if not busy or d.voice_busy:
            self.talk.pack(side="left")
            self.live.pack(side="left")
        if edit:
            self.pause.configure(text=t("Resume", "继续") if paused else t("Pause", "暂停"))
            self.pause.pack(side="left")
        if edit and d.task in {"realtime","local"}:
            self.mute.configure(text=t("Unmute", "取消静音") if muted else t("Mute mic", "麦克风静音"))
            self.mute.pack(side="left")
        self.card.pack_forget()
        self.gate.pack_forget()
        self.preview.pack_forget()
        self.transfer.pack_forget()
        self.review.pack_forget()
        if active or self.final or self.message:
            self.card.pack(fill="x", before=self.foot, pady=(10, 0))
            title = d.title_var.get() if active else self.final or self.message
            sub = self.message if active or self.final else ""
            if active and not sub:
                sub = d.why_var.get()
            if asking:
                proposal = d.confirm_holder["action"]
                if self.transfer["text"] and "element_id" in proposal.args:
                    self.transfer.pack(before=self.detail,fill="x",pady=(1,6))
                title = (t("Write this value?", "写入下方内容？") if proposal.kind=="set_value" else
                         t("Approve this step?", "允许这一步？") + "  " + d.title_var.get())
                sub = d.confirm_holder["preview"]
                if "text" in d.confirm_holder["action"].args:
                    self.review.configure(state="normal",height=min(5,1+len(sub)//36+sub.count("\n")))
                    self.review.delete("1.0", "end")
                    self.review.insert("1.0", sub)
                    self.review.configure(state="disabled")
                    self.review.pack(fill="x", pady=4)
                    sub = proposal.reason or t("Review the text before approving.", "请在确认之前核对内容。")
                    if self.zh and sub.startswith("Copy the visible value of "):
                        sub = "请检查来源和目标窗口，并核对将要复制的内容。"
                self.gate.pack(fill="x", pady=(8, 0))
                if self.folded:
                    self.fold()
            elif self.lines and not self.message:
                sub = "  ›  ".join(self.lines[-3:]) if len(self.lines)>1 else sub
            self.detail.configure(text=title[:145])
            self.sub.configure(text=sub[:200] + ("…" if len(sub)>200 else ""))
            if d.current_image and (not only or d.task=="demo") and (d.demo_active or asking or (not active and d.task in {"demo","preview"})):
                image = d.current_image.copy()
                if asking:
                    from PIL import ImageDraw
                    a = d.confirm_holder["action"].args
                    if "x" in a and "y" in a:
                        x,y = a["x"], a["y"]
                        image = image.crop((x-182,y-53,x+182,y+53))
                        ImageDraw.Draw(image).ellipse((171,42,193,64), outline=ACCENT, width=3)
                image.thumbnail((360, 137))
                self.photo = d.image_tk.PhotoImage(image)
                self.preview.configure(image=self.photo)
                self.preview.pack(before=self.detail, pady=(0, 7))
        self.report.pack_forget()
        if d.last_report and not busy:
            self.report.pack(side="left")
        if d.hotkey:
            keys = os.getenv("LOWGEAR_PANEL_HOTKEY", "Ctrl+Shift+Space")
            ptt = os.getenv("LOWGEAR_PTT_HOTKEY", "Ctrl+Alt+Space")
            hint = t(f"{keys}  open     {ptt}  talk     Esc ×2  stop", f"{keys} 唤出   {ptt} 说话   Esc ×2 停止")
        elif d.integrations:
            hint = t("Global shortcuts unavailable. Use the controls above.", "全局快捷键不可用，请使用上方按钮。")
        else:
            hint = t("Offline demo uses a simulated desktop.", "离线体验使用模拟桌面。")
        self.keyhint.configure(text=hint)
        if self.win.state() != "withdrawn":
            self.fit()
