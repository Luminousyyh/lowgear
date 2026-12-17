"""First-run and offline boundaries without a real desktop, credentials or network."""

import json
import sys
import time
from types import SimpleNamespace

import pytest

from lowgear.backends.simulated import SimulatedBackend
from lowgear.demo import DEMO_GOAL, run_demo
from lowgear.desk_settings import session_provider, test_planner as check_planner
from lowgear.errors import ProviderError
from lowgear.tray import TrayController


@pytest.mark.parametrize("address", [
    "", "localhost:11434", "http://example.org/v1", "http://localhost.example.org/v1",
    "https://user:key@example.org", "https://example.org/v1?secret=1", "https://[::bad",
    "https://example.org:70000", "https://example.org/v1/chat/completions/",
])
def test_setup_rejects_malformed_servers(address):
    with pytest.raises(ProviderError):
        session_provider("vision", address, "")


def test_setup_rejects_missing_model_or_required_key():
    with pytest.raises(ProviderError):
        session_provider(" ", "http://localhost:1234/v1", "")
    with pytest.raises(ProviderError):
        session_provider("vision", "https://api.openai.com/v1", "")


def test_sample_is_simulated_and_never_acts(monkeypatch):
    monkeypatch.setenv("LOWGEAR_API_KEY", "existing-credential")
    monkeypatch.setattr(SimulatedBackend, "execute", lambda *args: pytest.fail("executed sample action"))
    calls = []

    def transport(request, timeout):
        calls.append(json.loads(request.data))
        assert request.get_header("Authorization") is None
        assert request.full_url == "http://127.0.0.1:11434/v1/chat/completions"
        content = json.dumps(dict(action="click", x=10, y=15))
        return json.dumps({"choices": [{"message": {"content": content}}]}).encode()

    planner = session_provider("demo:7b", "http://127.0.0.1:11434/v1/", "")
    planner._transport = transport
    check_planner(planner)
    assert len(calls) == 1
    message = calls[0]["messages"][1]["content"]
    assert DEMO_GOAL in message[0]["text"]
    assert message[1]["image_url"]["url"].startswith("data:image/jpeg;base64,")


def test_stop_preview_does_not_execute_step(tmp_path):
    frames = []
    result = run_demo(tmp_path, on_observation=frames.append, stop_requested=lambda: bool(frames))
    assert result.status == "interrupted"
    assert len(frames) == 1
    assert result.report_path.is_file()
    assert '"type": "action"' not in (result.run_dir / "trace.jsonl").read_text(encoding="utf-8")


def test_tray_callbacks_receive_icon_and_item(monkeypatch):
    items = []
    events = []
    fake = SimpleNamespace(
        MenuItem=lambda title, callback: items.append(callback),
        Menu=lambda *args: None,
        Icon=lambda *args, **kwargs: SimpleNamespace(run=lambda: None, stop=lambda: None),
    )
    monkeypatch.setitem(sys.modules, "pystray", fake)
    tray = TrayController(events.append)
    assert tray.start()
    for handler in items:
        handler(object(), object())
    assert events == [action for _, action in tray.menu_actions()]
    tray.stop()


@pytest.mark.skipif(sys.platform != "win32", reason="Native Windows desk test")
def test_model_dialog_and_dry_run(tmp_path, monkeypatch):
    import tkinter as tk

    from PIL import ImageTk

    from lowgear.app import LowgearApp
    from lowgear.providers.openai_compatible import OpenAICompatibleProvider

    def widgets(node):
        for child in node.winfo_children():
            yield child
            yield from widgets(child)

    def wait_for(predicate):
        deadline = time.monotonic() + 10
        while not predicate() and time.monotonic() < deadline:
            root.update()
            time.sleep(.02)
        assert predicate()

    def plan(self, observation):
        from lowgear.actions import Action

        assert self.model == "test-vision"
        assert self.base_url == "http://127.0.0.1:11434/v1"
        assert self._api_key is None
        return Action("click", {"x": 10, "y": 10}, "test")

    monkeypatch.setattr(OpenAICompatibleProvider, "plan", plan)
    monkeypatch.setattr(SimulatedBackend, "execute", lambda *args: pytest.fail("dry run acted"))
    monkeypatch.setenv("LOWGEAR_API_KEY", "not-for-the-new-host")
    monkeypatch.setenv("LOWGEAR_MODEL", "")
    root = tk.Tk()
    root.withdraw()
    try:
        desk = LowgearApp(root, tk, ImageTk, "test", integrations=False, out_dir=tmp_path)
        monkeypatch.setattr(desk, "_backend_for_mode", lambda mode: SimulatedBackend())
        desk.settings_button.invoke()
        form = desk.settings_window
        buttons = {w.cget("text"): w for w in widgets(form) if isinstance(w, tk.Button)}
        _, model, key = [w for w in widgets(form) if isinstance(w, tk.Entry)]
        key.insert(0, "first-key")
        buttons["Ollama"].invoke()
        assert not key.get()
        model.insert(0, "test-vision")
        buttons["Test sample"].invoke()
        wait_for(lambda: str(buttons["Use for session"].cget("state")) == "normal")
        assert any("valid action" in str(w.cget("text")) for w in widgets(form) if isinstance(w, tk.Label))
        buttons["Use for session"].invoke()
        assert desk.settings_window is None
        desk.dry_button.invoke()
        wait_for(lambda: not desk.running)
        assert desk.status_var.get() == "Dry run complete"
        assert desk.last_report.is_file()
        assert "first-key" not in desk.last_report.read_text(encoding="utf-8")
    finally:
        root.destroy()
