"""A small, session-only vision planner dialog."""

from __future__ import annotations

import os
import queue
import threading

from .app import CARD, GREEN, INK, LINE, MUTED, RED
from .desk_settings import session_provider, test_planner
from .errors import ProviderError
from .providers.openai_compatible import DEFAULT_BASE_URL


def show_setup(desk) -> None:
    tk = desk.tk
    win = desk.settings_window = tk.Toplevel(desk.root)
    parent = desk.panel.win if desk.panel is not None and desk.panel.win.winfo_viewable() else desk.root
    t = desk.panel.t if parent is not desk.root else lambda en, zh: en
    win.title(t("Lowgear · Model setup", "Lowgear · 连接模型"))
    win.transient(parent)
    if parent is not desk.root:
        win.attributes("-topmost", True)
    win.configure(bg=CARD, padx=22, pady=18)
    win.resizable(False, False)
    cancel_download = threading.Event()

    def close():
        cancel_download.set()
        desk.settings_window = None
        win.destroy()

    def note(message, color=MUTED, size=10, weight="normal"):
        widget = tk.Label(win, text=message, font=(desk.sans, -round(1.3*size), weight), fg=color, bg=CARD,
                          justify="left", anchor="w", wraplength=435)
        widget.pack(fill="x", pady=(0, 5))
        return widget

    def field(title, initial="", secret=False):
        note(title, INK, 10, "bold")
        entry = tk.Entry(win, font=(desk.mono, 11), width=52, fg=INK, bg="#fffdf8", relief="flat",
                         highlightthickness=1, highlightbackground=LINE, show="*" if secret else "",
                         exportselection=False)
        entry.insert(0, initial)
        entry.pack(fill="x", ipady=6, pady=(0, 10))
        return entry

    note(t("Connect a model", "选择任务模型"), INK, 17, "bold")
    note(t("Use image input or read only the controls of selected windows.", "使用视觉模型，或只读取所选窗口的控件文字。"))
    preset = tk.Frame(win, bg=CARD)
    preset.pack(fill="x", pady=(4, 12))
    current = desk.planner
    if current and current.base_url == "On device":
        current = None
    url = field(t("Base URL", "服务地址"), current.base_url if current else os.getenv("LOWGEAR_BASE_URL") or DEFAULT_BASE_URL)
    model = field(t("Model ID", "模型 ID"), current.model if current else os.getenv("LOWGEAR_MODEL", ""))
    key = field(t("API key  \u00b7  leave blank for a local server", "API 密钥  ·  本地服务可留空"), secret=True)
    note(t("Keys stay in memory until you quit Lowgear. Re-enter the key when changing settings.", "密钥只在本次运行中保留。修改配置需重新填写密钥，彻底退出程序后失效。"))
    only = tk.BooleanVar(win, bool(getattr(current,"text_only",False)))
    checkbox = tk.Checkbutton(win, text=t("Controls only · no screenshots (Windows)", "仅共享控件文字，不发送截图（Windows）"),
                              variable=only, bg=CARD, fg=GREEN, font=(desk.sans,-14))
    checkbox.pack(anchor="w")
    note(t("Test uses synthetic content. Up to two requests may be billed.", "测试使用模拟内容，最多产生两次请求费用。"), INK)
    status = note(t("No test has run.", "尚未测试。"), MUTED)
    actions = tk.Frame(win, bg=CARD)
    actions.pack(fill="x", pady=(8, 0))
    fields = [url, model, key, checkbox]
    from .local_model import install, model_path
    results = queue.Queue()

    def changed(*_):
        status.configure(text=t("Settings changed. Test the sample or use these settings.", "可以测试示例或直接使用。"), fg=MUTED)

    def clear_key(*_):
        key.delete(0, "end")
        changed()

    # A pasted key belongs to the current destination only.
    url_var = tk.StringVar(win, url.get())
    url.configure(textvariable=url_var)
    url_var.trace_add("write", clear_key)
    for entry in (model, key):
        entry.bind("<KeyRelease>", changed)

    def choose(address):
        url_var.set(address)
        model.focus_set()

    for label, address in (("OpenAI", DEFAULT_BASE_URL), ("Ollama", "http://127.0.0.1:11434/v1"),
                           ("LM Studio", "http://127.0.0.1:1234/v1")):
        button = desk._button(preset, label, lambda base=address: choose(base))
        button.pack(side="left", padx=(0, 6))
        fields.append(button)

    def gguf():
        from tkinter import filedialog
        from .providers.controls import LocalGGUF, ControlPlanner
        path = filedialog.askopenfilename(parent=win,filetypes=[("GGUF","*.gguf")])
        if path:
            desk.planner = ControlPlanner(LocalGGUF(path))
            desk.model_var.set("On device · " + desk.planner.model)
            desk._set_status("Model selected","info")
            close()

    button = desk._button(preset,t("Local GGUF","本机 GGUF"),gguf)
    button.pack(side="left")
    fields.append(button)

    def local_qwen():
        import tkinter.messagebox as boxes
        from .providers.controls import LocalGGUF, ControlPlanner
        if not model_path().exists() and not boxes.askokcancel("Qwen2.5 1.5B",
                t("Download 1.12 GB from Hugging Face for on-device planning? This model uses selected Windows controls only.",
                  "从 Hugging Face 下载 1.12 GB 模型用于本机推理？此模型仅使用所选 Windows 窗口中的控件文字。"),
                parent=win):
            return
        for widget in fields:
            widget.configure(state="disabled")
        state = queue.Queue()
        def fetch():
            try:
                path = install(cancel_download,lambda n,total:state.put(("progress",n*100//total)))
                state.put(("ready",path))
            except Exception as exc:
                state.put(("error",str(exc)))
        def poll():
            if desk.settings_window is not win:
                return
            while not state.empty():
                kind, data = state.get()
                if kind == "ready" and data:
                    desk.planner = ControlPlanner(LocalGGUF(data))
                    desk.model_var.set("Qwen2.5 · on device")
                    desk._set_status("Model selected","info")
                    close()
                    return
                if kind == "error":
                    status.configure(text=data[:180],fg=RED)
                    for widget in fields:
                        widget.configure(state="normal")
                    return
                status.configure(text=f"Qwen2.5  ·  {data}%")
            win.after(150,poll)
        status.configure(text=t("Connecting or verifying…","正在连接或核对本地文件…"),fg=MUTED)
        threading.Thread(target=fetch,daemon=True).start()
        win.after(100,poll)

    qwen = desk._button(win,t("Use local Qwen2.5  ·  1.12 GB","使用本机 Qwen2.5  ·  1.12 GB"),local_qwen)
    qwen.pack(fill="x",before=checkbox,pady=(3,6))
    fields.append(qwen)

    def finish_test():
        if desk.settings_window is not win:
            return
        try:
            success, message = results.get_nowait()
        except queue.Empty:
            win.after(100, finish_test)
            return
        for widget in fields:
            widget.configure(state="normal")
        status.configure(text=message, fg=GREEN if success else RED)

    def send_sample(provider):
        try:
            test_planner(provider)
        except ProviderError as exc:
            results.put((False, str(exc)[:180]))
        except Exception:
            results.put((False, "Test failed. Check the endpoint, model ID and key."))
        else:
            results.put((True, t("The model returned a valid action. No action was executed.", "测试通过。已返回有效动作，未执行操作。")))

    def submit(test=False):
        try:
            provider = session_provider(model.get(), url.get(), key.get())
            if only.get():
                from .providers.controls import ControlPlanner
                provider = ControlPlanner(provider)
        except ProviderError as exc:
            status.configure(text=str(exc), fg=RED)
            return
        if test:
            for widget in fields:
                widget.configure(state="disabled")
            status.configure(text=t("Testing with a simulated screen\u2026", "正在发送内置示例图…"), fg=MUTED)
            provider.timeout = 25
            threading.Thread(target=send_sample, args=(provider,), daemon=True).start()
            win.after(100, finish_test)
            return
        desk.planner = provider
        desk.model_var.set(f"Session model: {provider.model}    /    {provider.base_url}")
        desk._set_status("Model selected", "info")
        desk._log("Planner set for this session. Dry run shares a screenshot and never acts.")
        close()

    def reset():
        desk.planner = None
        desk.model_var.set(desk._model_hint())
        desk._set_status("Idle")
        close()

    for label, callback, style in ((t("Use for session", "本次使用"), submit, "dark"), (t("Test sample", "测试示例"), lambda: submit(True), "outline"),
                                   (t("Reset", "重置"), reset, "outline"), (t("Cancel", "取消"), close, "outline")):
        button = desk._button(actions, label, callback, style)
        button.pack(side="left", padx=(0, 6))
        if label != t("Cancel","取消"):
            fields.append(button)
    win.protocol("WM_DELETE_WINDOW", close)
    win.bind("<Escape>", lambda _: close())
    win.grab_set()
    model.focus_set()
