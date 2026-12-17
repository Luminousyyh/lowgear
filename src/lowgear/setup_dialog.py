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
    win.title("Lowgear · Model setup")
    win.transient(desk.root)
    win.configure(bg=CARD, padx=22, pady=18)
    win.resizable(False, False)

    def close():
        desk.settings_window = None
        win.destroy()

    def note(message, color=MUTED, size=10, weight="normal"):
        widget = tk.Label(win, text=message, font=(desk.sans, size, weight), fg=color, bg=CARD,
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

    note("Connect a vision model", INK, 17, "bold")
    note("Use an OpenAI-compatible server. Settings apply to the planner in this window only. Voice services have separate settings.")
    preset = tk.Frame(win, bg=CARD)
    preset.pack(fill="x", pady=(4, 12))
    current = desk.planner
    url = field("Base URL", current.base_url if current else os.getenv("LOWGEAR_BASE_URL") or DEFAULT_BASE_URL)
    model = field("Vision model ID", current.model if current else os.getenv("LOWGEAR_MODEL", ""))
    key = field("API key  ·  leave blank for a local server", secret=True)
    note("Enter a fresh key if required. This form never loads a stored key. The session ends when Lowgear quits, including from the tray.")
    note("Test sample sends a generated image only. Your server may bill for up to two requests. Dry run and Go live send your real screen.", INK)
    status = note("No test has run.", MUTED)
    actions = tk.Frame(win, bg=CARD)
    actions.pack(fill="x", pady=(8, 0))
    fields = [url, model, key]
    results = queue.Queue()

    def changed(*_):
        status.configure(text="Settings changed. Test the sample or use these settings.", fg=MUTED)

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
            results.put((True, "The model returned a valid action. No action was executed."))

    def submit(test=False):
        try:
            provider = session_provider(model.get(), url.get(), key.get())
        except ProviderError as exc:
            status.configure(text=str(exc), fg=RED)
            return
        if test:
            for widget in fields:
                widget.configure(state="disabled")
            status.configure(text="Testing with a simulated screen…", fg=MUTED)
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

    for label, callback, style in (("Use for session", submit, "dark"), ("Test sample", lambda: submit(True), "outline"),
                                   ("Reset", reset, "outline"), ("Cancel", close, "outline")):
        button = desk._button(actions, label, callback, style)
        button.pack(side="left", padx=(0, 6))
        if label != "Cancel":
            fields.append(button)
    win.protocol("WM_DELETE_WINDOW", close)
    win.bind("<Escape>", lambda _: close())
    win.grab_set()
    model.focus_set()
