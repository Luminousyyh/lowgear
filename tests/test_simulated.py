from lowgear.actions import parse_action
from lowgear.backends.base import Geometry
from lowgear.backends.simulated import SAVE_NOTE, SimulatedBackend
from lowgear.loop import run_task
from lowgear.providers.scripted import ScriptedProvider
from lowgear.trace import read_trace

GEOMETRY = Geometry(screen_size=(1280, 800), image_size=(1280, 800))


def act(backend, **payload):
    return backend.execute(parse_action(payload), GEOMETRY)


def test_simulated_desktop_changes_state_only_when_controls_are_clicked():
    backend = SimulatedBackend()
    assert backend.capture().image.size == (1280, 800)
    assert "No note is open" in act(backend, action="type", text="hello")
    assert backend.state["text"] == ""
    assert "nothing changed" in act(backend, action="click", x=5, y=5)
    assert act(backend, action="click", x=232, y=212) == "Opened a new note."
    assert backend.state["open"] is True
    assert "Typed 5" in act(backend, action="type", text="hello")
    assert backend.state["text"] == "hello"
    assert backend.state["saved"] is False
    assert act(backend, action="click", x=1074, y=688) == "Saved the note."
    assert backend.state["saved"] is True
    assert "Saved the note" in act(backend, action="key", keys="ctrl+s")
    assert "No note is open" not in backend.capture().image.getbbox().__str__()


def test_simulated_keyboard_shortcuts_and_misc_actions():
    backend = SimulatedBackend()
    assert "Nothing to save" in act(backend, action="key", keys="ctrl+s")
    act(backend, action="click", x=232, y=212)
    assert "Nothing to save" in act(backend, action="key", keys="ctrl+s")
    act(backend, action="type", text="a note")
    assert "Saved" in act(backend, action="key", keys="cmd+s")
    assert backend.state["saved"] is True
    assert "Selected" in act(backend, action="key", keys="ctrl+a")
    assert "Pressed enter" in act(backend, action="key", keys="enter")
    assert "double click" in act(backend, action="double_click", x=1, y=1)
    assert "right click" in act(backend, action="right_click", x=1, y=1)
    assert "Dragged" in act(backend, action="drag", x1=1, y1=1, x2=5, y2=5)
    assert "Scrolled" in act(backend, action="scroll", x=1, y=1, direction="down")
    assert "Waited" in act(backend, action="wait", seconds=0.1)


def test_save_hitbox_constant_matches_click_coordinates():
    assert SAVE_NOTE[0] <= 1074 <= SAVE_NOTE[2]
    assert SAVE_NOTE[1] <= 688 <= SAVE_NOTE[3]


def test_simulated_backend_works_through_resized_observations(tmp_path):
    backend = SimulatedBackend()
    provider = ScriptedProvider(
        [
            {"action": "click", "x": 116, "y": 106},
            {"action": "type", "text": "scaled input"},
            {"action": "click", "x": 537, "y": 344},
            {"action": "finish", "summary": "done at half scale"},
        ]
    )
    result = run_task(
        goal="scaled demo",
        backend=backend,
        provider=provider,
        model="scripted",
        live=True,
        confirm_mode="none",
        max_width=640,
        out_dir=tmp_path,
    )
    assert result.status == "finished"
    assert backend.state == {"open": True, "text": "scaled input", "saved": True}
    observation = [e for e in read_trace(result.run_dir) if e["type"] == "observation"][0]
    assert (observation["image_width"], observation["image_height"]) == (640, 400)
    assert (observation["screen_width"], observation["screen_height"]) == (1280, 800)
