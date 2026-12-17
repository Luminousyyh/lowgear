import base64
import json
import subprocess
import time
from types import SimpleNamespace

import pytest
from PIL import Image

from lowgear import auth
from lowgear.actions import parse_action
from lowgear.backends.accessibility import AccessibilityBackend, format_tree, walk_tree
from lowgear.backends.base import Capture, Geometry
from lowgear.backends.guide import GuideBackend
from lowgear.cli import main
from lowgear.errors import ActionError, BackendError, ProviderError, VoiceError
from lowgear.hotkeys import PushToTalkState, parse_combo
from lowgear.live.fallback import FallbackVoiceSession
from lowgear.live.realtime import OpenAIRealtimeSession, RealtimeError, RealtimeSettings
from lowgear.mcp_server import McpServer
from lowgear.observe import build_observation
from lowgear.policy import Decision, Policy
from lowgear.providers import registry
from lowgear.providers.codex_cli import CodexCliProvider
from lowgear.providers.scripted import ScriptedProvider
from lowgear.tray import TrayController, tray_icon_image
from lowgear.tts import Speaker
from tests.fakes import FakeBackend, SequenceProvider


def test_element_actions_validate_and_policy_modes():
    action = parse_action({"action": "set_value", "element_id": "e4", "text": "hello"})
    assert action.brief() == "set_value(e4, 'hello')"
    with pytest.raises(ActionError):
        parse_action({"action": "invoke", "element_id": "bad id!"})
    with pytest.raises(ActionError):
        parse_action({"action": "invoke"})
    assert Policy("all", run_mode="background").check(action).decision is Decision.CONFIRM
    assert Policy("risky", run_mode="background").check(action).decision is Decision.CONFIRM
    invoke = parse_action({"action": "invoke", "element_id": "e1"})
    assert Policy("risky", run_mode="background").check(invoke).decision is Decision.ALLOW
    click = parse_action({"action": "click", "x": 1, "y": 2})
    assert Policy("none", run_mode="background").check(click).decision is Decision.DENY
    assert Policy("none", run_mode="drive").check(invoke).decision is Decision.DENY
    assert Policy("none", run_mode="drive").check(click).decision is Decision.ALLOW


class Rect:
    def __init__(self, x, y, w, h):
        self.left, self.top, self.right, self.bottom = x, y, x + w, y + h


class Pattern:
    def __init__(self, log, name, kind):
        self.log, self.name, self.kind = log, name, kind

    def Invoke(self): self.log.append((self.kind, "invoke", self.name))
    def SetValue(self, text): self.log.append((self.kind, "set_value", text))
    def Toggle(self): self.log.append((self.kind, "toggle", self.name))


class Control:
    def __init__(self, role, name, children=None, **kw):
        self.ControlTypeName, self.Name, self.Children = role, name, children or []
        self.BoundingRectangle = kw.get("rect", Rect(10, 10, 100, 30))
        self.IsEnabled = kw.get("enabled", True)
        self.IsPassword = kw.get("password", False)
        self.log = kw.get("log", [])
        self._value = kw.get("value", "")
        self._patterns = kw.get("patterns", {"invoke", "set_value", "toggle"})
        self.focused = False

    def GetChildren(self): return self.Children
    def GetValuePattern(self): return SimpleNamespace(Value=self._value, SetValue=lambda t: self.log.append(("value", "set_value", t))) if "set_value" in self._patterns else None
    def GetInvokePattern(self): return Pattern(self.log, self.Name, "invoke") if "invoke" in self._patterns else None
    def GetTogglePattern(self): return Pattern(self.log, self.Name, "toggle") if "toggle" in self._patterns else None
    def GetSelectionItemPattern(self): return None
    def SetFocus(self): self.focused = True


def test_accessibility_tree_redacts_passwords_and_acts_without_pointer(tmp_path):
    log = []
    password = Control("EditControl", "Password", password=True, value="secret", log=log)
    button = Control("ButtonControl", "Save", log=log)
    root = Control("WindowControl", "Demo", [button, password])
    nodes = walk_tree(root)
    ids = {node.name: node.element_id for node in nodes}
    assert ids["Save"] == "e1" and ids["Password"] == "e2"
    tree = format_tree(nodes)
    assert "password:true" in tree and "secret" not in tree

    class Desktop:
        name = "fake-desktop"
        def capture(self):
            return Capture(Image.new("RGB", (300, 200), (240, 240, 240)), (300, 200))

    backend = AccessibilityBackend(desktop=Desktop())
    backend._foreground_root = lambda: root
    capture = backend.capture()
    assert capture.view.startswith("Window 'Demo'")
    click = backend.execute(parse_action({"action": "invoke", "element_id": ids["Save"]}), Geometry((300, 200), (300, 200)))
    assert "Invoked" in click and log[-1] == ("invoke", "invoke", "Save")
    backend.execute(parse_action({"action": "set_value", "element_id": ids["Save"], "text": "abc"}), Geometry((300, 200), (300, 200)))
    assert log[-1] == ("value", "set_value", "abc")
    backend.execute(parse_action({"action": "toggle", "element_id": ids["Save"]}), Geometry((300, 200), (300, 200)))
    with pytest.raises(BackendError, match="password"):
        backend.execute(parse_action({"action": "set_value", "element_id": ids["Password"], "text": "x"}), Geometry((300, 200), (300, 200)))
    with pytest.raises(BackendError, match="not available in background"):
        backend.execute(parse_action({"action": "click", "x": 1, "y": 2}), Geometry((300, 200), (300, 200)))
    with pytest.raises(BackendError, match="latest observation"):
        backend.execute(parse_action({"action": "invoke", "element_id": "e99"}), Geometry((300, 200), (300, 200)))


def test_guide_backend_never_inputs_and_honors_stop():
    calls = []

    class Overlay:
        def __init__(self, result): self.result = result
        def show(self, action, geometry, reason=""): calls.append((action.kind, geometry.to_screen(action.args["x"], action.args["y"]))); return self.result

    backend = GuideBackend(desktop=FakeBackend(), overlay=Overlay("next"))
    geom = Geometry((1920, 1080), (1280, 720))
    output = backend.execute(parse_action({"action": "click", "x": 640, "y": 360}), geom)
    assert "no input sent" in output and calls[-1] == ("click", (960, 540))
    stopped = []
    backend2 = GuideBackend(desktop=FakeBackend(), overlay=Overlay("stop"), on_stop=lambda: stopped.append(True))
    with pytest.raises(BackendError, match="Guide stopped"):
        backend2.execute(parse_action({"action": "click", "x": 1, "y": 1}), geom)
    assert stopped == [True]


def test_registry_resolves_providers_and_keys(monkeypatch):
    for name in ("LOWGEAR_PROVIDER", "LOWGEAR_MODEL", "LOWGEAR_BASE_URL", "LOWGEAR_API_KEY", "DEEPSEEK_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(auth, "keyring_key", lambda provider: None)
    with pytest.raises(ProviderError):
        registry.resolve("deepseek:deepseek-chat")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-test")
    resolved = registry.resolve("deepseek:deepseek-chat")
    assert resolved["base_url"] == "https://api.deepseek.com/v1" and resolved["model"] == "deepseek-chat"
    provider = registry.build_provider("deepseek:deepseek-chat")
    assert provider.model == "deepseek-chat" and provider.base_url.endswith("/v1")
    local = registry.resolve("ollama:llava")
    assert local["api_key"] is None
    with pytest.raises(ProviderError):
        registry.resolve("unknown:x")
    with pytest.raises(ProviderError, match="live-voice"):
        registry.build_provider("openai-realtime:gpt-realtime")
    assert any(row["vendor"] == "deepseek" for row in registry.status_rows())


class FakeKeyring:
    def __init__(self): self.data = {}
    def set_password(self, service, name, key): self.data[(service, name)] = key
    def get_password(self, service, name): return self.data.get((service, name))
    def delete_password(self, service, name): self.data.pop((service, name), None)


def test_auth_key_storage_and_codex_status(monkeypatch):
    store = FakeKeyring()
    monkeypatch.setattr(auth, "_keyring", lambda: store)
    for name in ("OPENAI_API_KEY", "LOWGEAR_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    auth.set_key("openai", "sk-abc")
    assert auth.keyring_key("openai") == "sk-abc"
    assert auth.key_status("openai").source == "keyring"
    assert auth.clear_key("openai") is True
    monkeypatch.setattr(auth, "find_codex", lambda: "codex")
    monkeypatch.setattr(auth.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a[0], 0, "Logged in using ChatGPT\n", ""))
    status = auth.codex_status()
    assert status.installed and status.logged_in
    monkeypatch.setattr(auth.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a[0], 1, "", "Not logged in"))
    assert auth.codex_status().logged_in is False


def test_codex_cli_provider_uses_read_only_exec_and_parses_action(monkeypatch):
    obs = build_observation(FakeBackend(), "click it", 1, 3, [])
    seen = {}

    def fake_run(cmd, **kwargs):
        seen["cmd"] = cmd
        seen["cwd"] = kwargs.get("cwd")
        line = json.dumps({"type": "item.completed", "item": {"type": "agent_message", "text": '{"action":"click","x":10,"y":20}'}})
        return subprocess.CompletedProcess(cmd, 0, line + "\n", "")

    monkeypatch.setattr("lowgear.providers.codex_cli.subprocess.run", fake_run)
    action = CodexCliProvider(codex="codex").plan(obs)
    assert action.kind == "click" and action.args == {"x": 10, "y": 20}
    assert seen["cmd"][1:4] == ["exec", "--json", "--sandbox"] and "read-only" in seen["cmd"]
    assert "--image" in seen["cmd"]


def test_speaker_system_and_cloud_backends():
    spoken = []
    speaker = Speaker("system", system_runner=spoken.append)
    speaker.speak("hello")
    assert spoken == ["hello"]
    requests = []
    played = []
    def transport(req, timeout):
        requests.append(json.loads(req.data.decode()))
        return b"RIFF" + b"\x00" * 20
    cloud = Speaker("openai", transport=transport, player=played.append, voice="nova", model="tts-1")
    cloud.speak("hi")
    assert requests[0]["voice"] == "nova" and played and played[0].startswith(b"RIFF")


class FakeTransport:
    def __init__(self, incoming):
        self.incoming = list(incoming)
        self.sent = []
        self.closed = False
    def send(self, text): self.sent.append(json.loads(text))
    def recv(self):
        if self.incoming:
            return json.dumps(self.incoming.pop(0))
        time.sleep(0.01)
        return None
    def close(self): self.closed = True


class FakeMic:
    def __init__(self): self.chunks = [b"\x01\x00" * 100, None]
    def read(self): return self.chunks.pop(0) if self.chunks else None
    def close(self): pass


class FakePlayer:
    def __init__(self): self.fed = []; self.flushed = 0
    def feed(self, pcm): self.fed.append(pcm)
    def flush(self): self.flushed += 1
    def close(self): pass


def make_realtime(transport, backend, confirm_mode="none", confirm=None, stop_flag=None, events=None):
    stop_flag = stop_flag or {"stop": False}
    def on_event(ev):
        if events is not None:
            events.append(ev)
        if ev.get("type") == "response_done":
            stop_flag["stop"] = True
    player = FakePlayer()
    session = OpenAIRealtimeSession(
        backend=backend,
        settings=RealtimeSettings(frame_interval=0.05),
        policy=Policy(confirm_mode, run_mode="drive"),
        confirm=confirm,
        on_event=on_event,
        stop_requested=lambda: stop_flag["stop"],
        transport=transport,
        mic=FakeMic(),
        player=player,
        frame_thread=False,
    )
    return session, player


def test_realtime_session_streams_audio_screen_and_actions():
    events = []
    incoming = [
        {"type": "response.created"},
        {"type": "response.audio.delta", "delta": base64.b64encode(b"pcmdata").decode()},
        {"type": "conversation.item.input_audio_transcription.completed", "transcript": "open it"},
        {"type": "response.audio_transcript.done", "transcript": "Opening it."},
        {"type": "response.function_call_arguments.done", "call_id": "c1", "name": "computer_action", "arguments": json.dumps({"action": "click", "x": 10, "y": 20, "reason": "smoke"})},
        {"type": "response.done"},
    ]
    transport = FakeTransport(incoming)
    backend = FakeBackend()
    session, player = make_realtime(transport, backend, events=events)
    assert session.run(max_seconds=2) == "stopped"
    types = [msg["type"] for msg in transport.sent]
    assert types[0] == "session.update" and transport.sent[0]["session"]["tools"][0]["name"] == "computer_action"
    assert "input_audio_buffer.append" in types
    assert any(m["type"] == "conversation.item.create" and m["item"]["role"] == "user" for m in transport.sent)
    assert any(m.get("item", {}).get("type") == "function_call_output" for m in transport.sent)
    assert "response.create" in types
    assert player.fed == [b"pcmdata"] and player.flushed >= 0
    assert len(backend.executed) == 1 and backend.executed[0][0].kind == "click"
    assert [e["type"] for e in events if e["type"] in {"user_text", "assistant_text", "action", "result"}] == ["user_text", "assistant_text", "action", "result"]
    assert transport.closed


def test_realtime_confirmation_declined_and_error_event():
    arg = {"type": "response.function_call_arguments.done", "call_id": "c1", "name": "computer_action", "arguments": json.dumps({"action": "click", "x": 1, "y": 1})}
    transport = FakeTransport([arg, {"type": "response.done"}])
    backend = FakeBackend()
    session, _ = make_realtime(transport, backend, confirm_mode="all", confirm=lambda action, reason: False)
    session.run(max_seconds=2)
    assert backend.executed == []
    assert any("Declined" in m.get("item", {}).get("output", "") for m in transport.sent)

    bad = OpenAIRealtimeSession(backend=FakeBackend(), transport=FakeTransport([{"type": "error", "error": {"message": "bad key"}}]), frame_thread=False, audio_threads=False, stop_requested=lambda: False)
    with pytest.raises(RealtimeError, match="bad key"):
        bad.run(max_seconds=1)


def test_fallback_voice_session_runs_turns_and_speaks(tmp_path):
    flag = {"stop": False}
    spoken = []
    events = []
    def recorder():
        if flag["stop"]:
            return None
        return b"RIFFwav"
    def transcriber(wav):
        return "finish please"

    def speak(text):
        spoken.append(text)
        flag["stop"] = True
    backend = FakeBackend()
    provider = SequenceProvider([{"action": "finish", "summary": "All done."}])
    session = FallbackVoiceSession(
        backend=backend, provider=provider, model="m", mode="drive", confirm_mode="none",
        on_event=events.append, stop_requested=lambda: flag["stop"], recorder=recorder,
        transcriber=transcriber, speaker=SimpleNamespace(speak=speak), out_dir=tmp_path,
    )
    assert session.run(max_turns=1) in {"completed", "stopped"}
    assert spoken == ["All done."] and session.last_result.status == "finished"
    assert any(e["type"] == "user_text" for e in events)


def test_mcp_server_handshake_and_safety_gating(tmp_path):
    server = McpServer(allow_live=False, confirm_mode="risky", out_dir=tmp_path,
                       backend_factory=lambda mode: FakeBackend(),
                       provider_factory=lambda spec: SequenceProvider([{"action": "finish", "summary": "ok"}]))
    init = server.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}})
    assert init["result"]["serverInfo"]["name"] == "lowgear"
    tools = server.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"]
    assert any(t["name"] == "lowgear_run_task" for t in tools)
    assert server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    denied = server.call_tool("lowgear_run_task", {"text": "go", "mode": "drive"})
    assert denied["isError"] and "allow-live" in denied["content"][0]["text"]
    planned = server.call_tool("lowgear_run_task", {"text": "go", "mode": "dry-run"})
    payload = json.loads(planned["content"][0]["text"])
    assert payload["status"] == "planned" and payload["report"]
    assert server.call_tool("lowgear_status", {})["isError"] is False
    assert server.handle({"jsonrpc": "2.0", "id": 9, "method": "nope"})["error"]["code"] == -32601


def test_mcp_allow_live_still_has_no_implicit_confirmation(tmp_path):
    server = McpServer(allow_live=True, confirm_mode="risky", out_dir=tmp_path,
                       backend_factory=lambda mode: FakeBackend(),
                       provider_factory=lambda spec: SequenceProvider([{"action": "type", "text": "hello"}]))
    result = server.call_tool("lowgear_run_task", {"text": "type", "mode": "drive"})
    payload = json.loads(result["content"][0]["text"])
    assert payload["status"] == "declined"


def test_tray_mapping_and_ptt_state_machine():
    actions = []
    tray = TrayController(actions.append)
    for _label, action in tray.menu_actions():
        tray.dispatch(action)
    assert actions == ["panel", "open", "stop", "guide", "live", "quit"]
    assert tray_icon_image(32).size == (32, 32)
    assert parse_combo("off") == frozenset()
    state = PushToTalkState(frozenset({"ctrl", "alt", "space"}))
    assert state.press("ctrl") is None
    assert state.press("alt") is None
    assert state.press("space") == "start"
    assert state.press("space") is None
    assert state.release("alt") == "stop"
    assert state.release("ctrl") is None


def test_cli_models_and_auth_status(capsys, monkeypatch):
    for name in ("OPENAI_API_KEY", "DEEPSEEK_API_KEY", "OPENROUTER_API_KEY", "LOWGEAR_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    assert main(["models"]) == 0
    out = capsys.readouterr().out
    assert "deepseek" in out and "chatgpt" in out
    assert main(["auth", "status"]) == 0
    assert "codex" in capsys.readouterr().out
