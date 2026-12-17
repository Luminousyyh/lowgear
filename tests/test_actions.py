import json

import pytest

from lowgear.actions import Action, normalize_keys, parse_action, validate_action
from lowgear.errors import ActionError


def test_parse_fenced_click_and_normalize_reason():
    text = '```json\n{"action": "Click", "x": 640, "y": "not-used", "reason": " hi "}\n```'
    with pytest.raises(ActionError):
        parse_action(text)


def test_parse_fenced_click():
    text = '```json\n{"action": "Click", "x": 640, "y": 360, "reason": " open it "}\n```'
    action = parse_action(text)
    assert action.kind == "click"
    assert action.args == {"x": 640, "y": 360}
    assert action.reason == "open it"


def test_parse_json_with_surrounding_prose_and_braces_in_string():
    text = 'Here is my choice: {"action": "type", "text": "a } brace", "reason": "x"} thanks'
    action = parse_action(text)
    assert action.kind == "type"
    assert action.args["text"] == "a } brace"


def test_parse_direct_mapping_and_whole_float_coordinates():
    action = parse_action({"action": "click", "x": 12.0, "y": 30})
    assert action.args == {"x": 12, "y": 30}


@pytest.mark.parametrize(
    "payload, message",
    [
        ({"action": "teleport"}, "Unknown action"),
        ({"action": "click", "x": 1}, "Missing field"),
        ({"action": "click", "x": 1, "y": 2, "z": 3}, "Unexpected field"),
        ({"action": "click", "x": -1, "y": 2}, "must not be negative"),
        ({"action": "click", "x": 1.5, "y": 2}, "whole pixel"),
        ({"action": "click", "x": "1", "y": 2}, "must be a number"),
        ({"action": "type", "text": ""}, "must not be empty"),
        ({"action": "type", "text": "x" * 2001}, "too long"),
        ({"action": "key", "keys": "ctrl+banana"}, "Unsupported key"),
        ({"action": "wait", "seconds": 9}, "between 0.1 and 5.0"),
        ({"action": "scroll", "x": 1, "y": 2, "direction": "sideways"}, "up.*down"),
        ({"action": "scroll", "x": 1, "y": 2, "direction": "up", "amount": 0}, "amount"),
    ],
)
def test_invalid_actions_are_rejected(payload, message):
    with pytest.raises(ActionError, match=message):
        parse_action(payload)


def test_unparseable_text_and_unfinished_object():
    with pytest.raises(ActionError, match="Could not parse|did not contain"):
        parse_action("no json at all")
    with pytest.raises(ActionError, match="unfinished"):
        parse_action('{"action": "wait", "seconds": 1')


def test_coordinate_bounds_use_observed_image_size():
    assert parse_action({"action": "click", "x": 1279, "y": 799}, image_size=(1280, 800)).args == {
        "x": 1279,
        "y": 799,
    }
    with pytest.raises(ActionError, match="outside the observed screenshot"):
        parse_action({"action": "click", "x": 1280, "y": 10}, image_size=(1280, 800))
    with pytest.raises(ActionError, match="outside the observed screenshot"):
        parse_action({"action": "drag", "x1": 1, "y1": 1, "x2": 1, "y2": 800}, image_size=(1280, 800))


def test_key_normalization_and_aliases():
    assert normalize_keys("Ctrl + Shift + S") == "ctrl+shift+s"
    assert normalize_keys("control+return") == "ctrl+enter"
    assert normalize_keys("ctrl+ctrl+s") == "ctrl+s"
    assert normalize_keys("win+r") == "win+r"
    assert normalize_keys("f12") == "f12"
    assert normalize_keys("escape") == "esc"


def test_defaults_for_scroll_and_wait():
    assert parse_action({"action": "scroll", "x": 5, "y": 6, "direction": "down"}).args["amount"] == 3
    assert parse_action({"action": "wait"}).args["seconds"] == 0.5


def test_finish_summary_is_trimmed_and_reason_capped():
    action = validate_action(Action("finish", {"summary": "  all done  "}, "r" * 900))
    assert action.args["summary"] == "all done"
    assert len(action.reason) == 500


def test_action_brief_and_roundtrip():
    action = parse_action({"action": "type", "text": "hello", "reason": "say hi"})
    assert action.brief() == "type('hello')"
    assert action.to_dict() == {"action": "type", "text": "hello", "reason": "say hi"}
    assert json.loads(json.dumps(action.to_dict()))["action"] == "type"
