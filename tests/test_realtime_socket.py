"""A loopback server exercises actual WebSocket framing without a cloud account."""

import json
import threading

import pytest

from lowgear.live.realtime import OpenAIRealtimeSession
from lowgear.policy import Policy
from lowgear.session import SessionControls
from tests.fakes import FakeBackend

serve = pytest.importorskip("websockets.sync.server").serve


def test_text_during_voice_confirmation_over_a_local_socket(monkeypatch):
    controls, backend = SessionControls(pace="fast"), FakeBackend()
    observed, events = [], []
    done = threading.Event()

    def handle(peer):
        observed.append(peer.request.headers.get("Authorization"))
        observed.append(json.loads(peer.recv(timeout=4))["type"])
        observed.append(json.loads(peer.recv(timeout=4))["item"]["content"][-1]["type"])
        peer.send(json.dumps({"type":"response.created","response":{"id":"one"}}))
        peer.send(json.dumps({
            "type":"response.function_call_arguments.done", "response_id":"one",
            "call_id":"original", "name":"computer_action",
            "arguments":json.dumps({"action":"click","x":44,"y":64})}))
        while True:
            ev = json.loads(peer.recv(timeout=5))
            observed.append(ev["type"])
            if ev["type"] == "conversation.item.create" and ev["item"].get("content"):
                observed.append(ev["item"]["content"][-1].get("text"))
            if ev["type"] == "response.create":
                break
        peer.send(json.dumps({"type":"response.created","response":{"id":"two"}}))
        peer.send(json.dumps({"type":"response.output_audio_transcript.done","transcript":"Just explaining."}))
        peer.send(json.dumps({"type":"response.done","response":{"id":"two"}}))
        done.wait(3)

    def confirm(*_):
        controls.interrupt("Explain only")
        return True

    def event(ev):
        events.append(ev)
        if ev["type"] == "response_done":
            done.set()

    monkeypatch.setenv("OPENAI_API_KEY", "never-forward")
    monkeypatch.delenv("LOWGEAR_REALTIME_API_KEY", raising=False)
    monkeypatch.setenv("NO_PROXY","127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy","127.0.0.1,localhost")
    with serve(handle, "127.0.0.1", 0) as server:
        port = server.socket.getsockname()[1]
        monkeypatch.setenv("LOWGEAR_REALTIME_URL", f"ws://127.0.0.1:{port}/realtime")
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            session = OpenAIRealtimeSession(backend=backend, controls=controls,
                on_event=event, policy=Policy("all"), confirm=confirm, frame_thread=False,
                stop_requested=done.is_set)
            session.run(max_seconds=8)
        finally:
            server.shutdown()
            worker.join(3)

    assert observed[:3] == [None,"session.update","input_image"]
    assert "response.cancel" in observed and "Explain only" in observed
    assert done.is_set() and session.closed and not backend.executed
    assert any(e.get("text") == "Just explaining." for e in events)
