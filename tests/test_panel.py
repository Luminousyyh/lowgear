"""Test the real popover, guard and protocol without controlling someone's computer."""

import json
import os
import sys
import threading
import time

import pytest

from lowgear.actions import parse_action
from lowgear.backends.base import Geometry
from lowgear.errors import BackendError
from lowgear.live.realtime import OpenAIRealtimeSession, RealtimeError, RealtimeSettings
from lowgear.loop import run_task
from lowgear.policy import Policy
from lowgear.session import SessionControls
from lowgear.target import FocusGuard
from lowgear.trace import redact_action
from tests.fakes import FakeBackend, SequenceProvider
from tests.test_v03 import FakePlayer, FakeTransport

CLICK = {"action": "click", "x": 80, "y": 30, "reason": "Open a note"}
DONE = {"action": "finish", "summary": "OK"}
CALL = {"type": "response.function_call_arguments.done", "call_id": "a",
        "name": "computer_action", "arguments": json.dumps(CLICK), "response_id": "old"}


@pytest.mark.parametrize("when", ["capture", "planning", "approval", "pacing"])
def test_replan_discards_the_old_action(tmp_path, when):
    controls = SessionControls("short answers", "fast")
    backend = FakeBackend()
    planner = SequenceProvider([CLICK, DONE] if when != "capture" else [DONE])
    calls = []
    def update(stage):
        if stage == when and not calls:
            calls.append(stage)
            controls.interrupt("stop clicking")
    def approve(*args):
        update("approval")
        return True
    def event(ev):
        if ev["type"] == "confirmation":
            update("pacing")
    original = planner.plan
    def plan(obs):
        update("planning")
        return original(obs)
    planner.plan = plan
    result = run_task(goal="note", model="example", backend=backend, provider=planner, live=True,
                      controls=controls, out_dir=tmp_path, confirm=approve, on_event=event,
                      on_observation=lambda obs: update("capture"))
    assert calls and not backend.executed and result.status == "finished"
    assert "short answers" in planner.observations[-1].goal
    assert "stop clicking" in planner.observations[-1].goal
    assert "stop clicking" not in (result.run_dir / "trace.jsonl").read_text(encoding="utf-8")


def test_stop_when_paused(tmp_path):
    controls = SessionControls()
    controls.pause()
    backend = FakeBackend()
    result = run_task(goal="test", model="local", backend=backend, provider=SequenceProvider([CLICK]),
                      out_dir=tmp_path, controls=controls, stop_requested=lambda: True)
    assert result.status == "interrupted" and not backend.captures


def test_stale_live_voice_response_does_not_click():
    controls = SessionControls("concise", "fast")
    backend, transport, player = FakeBackend(), FakeTransport([]), FakePlayer()
    session = OpenAIRealtimeSession(backend=backend, controls=controls, transport=transport,
                                    player=player, policy=Policy("none", run_mode="drive"))
    session._session_update()
    cfg = transport.sent[-1]["session"]
    assert cfg["type"] == "realtime" and "concise" in cfg["instructions"]
    assert cfg["audio"]["input"]["format"]["rate"] == 24000
    session._handle_event({"type":"response.created","response":{"id":"old"}})
    controls.interrupt("explain instead")
    session._apply_notes()
    assert transport.sent[-2]["item"]["content"] == [{"type":"input_text","text":"explain instead"}]
    assert "response.cancel" in [x["type"] for x in transport.sent]
    session._handle_event(CALL)
    session._handle_event({"type":"response.created","response":{"id":"new"}})
    session._handle_event(CALL)
    assert not backend.executed
    session._handle_event({"type":"response.output_audio.delta", "delta":"YWJj"})
    assert player.fed == [b"abc"]
    session._handle_event({**CALL, "response_id":"new"})
    assert len(backend.executed) == 1


def test_live_voice_stop_during_confirm():
    controls = SessionControls()
    stopped = threading.Event()
    def confirm(*args):
        stopped.set()
        return True
    backend = FakeBackend()
    session = OpenAIRealtimeSession(backend=backend, controls=controls, transport=FakeTransport([]),
                stop_requested=stopped.is_set, policy=Policy("all"), confirm=confirm)
    session._handle_event(CALL)
    assert stopped.is_set() and not backend.executed


def test_speech_during_approval_aborts_pending_action():
    controls = SessionControls()
    backend = FakeBackend()
    transport = FakeTransport([CALL])
    def confirm(*args):
        transport.incoming.append({"type":"input_audio_buffer.speech_started"})
        until = time.monotonic()+2
        while not controls.revision and time.monotonic() < until:
            time.sleep(.01)
        return True
    stop = threading.Event()
    session = OpenAIRealtimeSession(backend=backend, controls=controls, transport=transport,
                confirm=confirm, policy=Policy("all"), frame_thread=False, stop_requested=stop.is_set,
                on_event=lambda e: stop.set() if e["type"] == "speech_started" else None)
    session.run(max_seconds=3)
    assert stop.is_set() and transport.closed and not backend.executed


def test_muted_audio_is_dropped():
    controls = SessionControls()
    controls.muted.set()
    transport = FakeTransport([])
    class Mic:
        def read(self):
            session._stop.set()
            return b"private"
    session = OpenAIRealtimeSession(backend=FakeBackend(), controls=controls, mic=Mic(), transport=transport)
    session._mic_loop()
    assert not transport.sent


def test_openai_key_never_reaches_custom_host(monkeypatch):
    monkeypatch.setenv("LOWGEAR_REALTIME_URL", "wss://api.openai.com.example.org/live")
    session = OpenAIRealtimeSession(backend=FakeBackend(), settings=RealtimeSettings(api_key="example"))
    with pytest.raises(RealtimeError, match="custom server"):
        session._connect()


def test_focus_guard_refuses_unrelated_window_and_own_buttons():
    class Focus:
        current = 1
        def active(self): return self.current
        def restore(self, hwnd): self.current = hwnd
        def under(self, x, y): return 2
        def owner(self, hwnd): return os.getpid() if hwnd == 2 else os.getpid()+1
    backend, focus = FakeBackend(), Focus()
    guard = FocusGuard(backend, focus)
    geometry = Geometry(backend.size, backend.size)
    guard.capture()
    focus.current = 3
    text = parse_action({"action":"type", "text":"example"})
    with pytest.raises(BackendError, match="changed"):
        guard.execute(text, geometry)
    with pytest.raises(BackendError, match="Move"):
        guard.execute(parse_action(CLICK), geometry)
    assert not backend.executed
    focus.current = 2
    guard.execute(text, geometry)
    assert focus.current == 1 and len(backend.executed) == 1
    action = parse_action({"action":"set_value", "element_id":"e1", "text":"private"})
    assert "private" not in str(redact_action(action))


@pytest.mark.skipif(sys.platform != "win32", reason="Windows Tk")
def test_panel_end_to_end(tmp_path):
    # The app owns one Tcl interpreter per process. Recreating it immediately
    # after the desk test intermittently fails in the Windows Tcl loader.
    import subprocess
    subprocess.run([sys.executable, "-c", """
from pathlib import Path
import sys, pytest
from tests.test_panel import exercise_panel
with pytest.MonkeyPatch.context() as patch:
    exercise_panel(patch, Path(sys.argv[1]))
""", str(tmp_path)], check=True, timeout=40)


def exercise_panel(monkeypatch, tmp_path):
    import tkinter as tk
    from PIL import ImageTk
    from lowgear.app import LowgearApp
    from lowgear.panel import Pocket
    root = tk.Tk()
    root.withdraw()
    root.tk.call("tk","scaling",1.0)
    errors = []
    root.report_callback_exception = lambda *args: errors.append(args)
    def wait(condition):
        deadline = time.monotonic() + 6
        while not condition() and not errors and time.monotonic() < deadline:
            root.update()
            time.sleep(.02)
        assert not errors and condition()
    try:
        desk = LowgearApp(root,tk,ImageTk,"write",integrations=False,out_dir=tmp_path)
        p = desk.panel = Pocket(desk)
        monkeypatch.setattr(p,"show",lambda **kw: None)
        backend = FakeBackend()
        monkeypatch.setattr(desk,"_backend_for_mode",lambda mode: backend)
        desk.planner = SequenceProvider([CLICK, {**CLICK,"x":90}, DONE])
        desk.planner.model = "test"
        p.language()
        p.fold()
        p.fold()
        p.pick("drive")
        p.go.invoke()
        assert desk.pending_start
        desk.emergency_stop()
        assert not desk.pending_start and not backend.captures
        p.go.invoke()
        p.launch()
        wait(lambda: desk.confirm_holder and desk.status_var.get()=="Awaiting approval")
        p.render()
        assert p.gate.winfo_manager() == "pack"
        p.note.set("new destination")
        p.go.invoke()
        wait(lambda: desk.confirm_holder and desk.confirm_holder["action"].args["x"]==90)
        p.render()
        p.allow.invoke()
        wait(lambda: not desk.running)
        assert len(backend.executed)==1 and backend.executed[0][0].args["x"]==90
        assert desk.last_report.is_file() and p.final=="OK"
        assert "new destination" in desk.planner.observations[-1].goal
        p.pick("dry-run")
        desk.planner.actions.append(CLICK)
        p.send()
        p.launch()
        wait(lambda: not desk.running)
        assert desk.status_var.get()=="Dry run complete" and len(backend.executed)==1
    finally:
        root.destroy()
