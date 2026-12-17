import pytest

from lowgear.actions import parse_action
from lowgear.policy import Decision, Policy


def decide(mode, payload):
    return Policy(mode).check(parse_action(payload))


def test_all_mode_confirms_every_real_action_but_not_finish():
    assert decide("all", {"action": "click", "x": 1, "y": 2}).decision is Decision.CONFIRM
    assert decide("all", {"action": "type", "text": "hello"}).decision is Decision.CONFIRM
    assert decide("all", {"action": "finish", "summary": "done"}).decision is Decision.ALLOW


def test_risky_mode_allows_plain_pointer_scroll_and_wait():
    for payload in (
        {"action": "click", "x": 1, "y": 2},
        {"action": "double_click", "x": 1, "y": 2},
        {"action": "scroll", "x": 1, "y": 2, "direction": "down"},
        {"action": "wait", "seconds": 1},
        {"action": "key", "keys": "enter"},
        {"action": "key", "keys": "tab"},
    ):
        assert decide("risky", payload).decision is Decision.ALLOW, payload


def test_risky_mode_confirms_text_drag_right_click_and_modified_keys():
    assert decide("risky", {"action": "type", "text": "hello"}).decision is Decision.CONFIRM
    assert decide("risky", {"action": "drag", "x1": 1, "y1": 1, "x2": 5, "y2": 5}).decision is Decision.CONFIRM
    assert decide("risky", {"action": "right_click", "x": 1, "y": 2}).decision is Decision.CONFIRM
    ctrl_s = decide("risky", {"action": "key", "keys": "ctrl+s"})
    assert ctrl_s.decision is Decision.CONFIRM
    assert decide("risky", {"action": "key", "keys": "command+v"}).decision is Decision.CONFIRM
    assert decide("risky", {"action": "key", "keys": "shift+tab"}).decision is Decision.ALLOW


def test_sensitive_text_reason_in_risky_mode():
    result = decide("risky", {"action": "type", "text": "please delete this"})
    assert result.decision is Decision.CONFIRM
    assert "sensitive" in result.reason.lower()


def test_none_mode_allows_actions_but_keeps_hard_denials():
    assert decide("none", {"action": "click", "x": 1, "y": 2}).decision is Decision.ALLOW
    assert decide("none", {"action": "type", "text": "hi"}).decision is Decision.ALLOW
    for keys in ("ctrl+alt+delete", "Ctrl + Alt + Delete", "alt+ctrl+delete", "shift+ctrl+alt+delete"):
        result = decide("none", {"action": "key", "keys": keys})
        assert result.decision is Decision.DENY, keys
        assert "always refused" in result.reason
    assert decide("all", {"action": "key", "keys": "ctrl+alt+delete"}).decision is Decision.DENY


def test_invalid_action_is_denied_not_raised():
    result = Policy("none").check(parse_action({"action": "click", "x": 1, "y": 2}))
    assert result.decision is Decision.ALLOW
    from lowgear.actions import Action

    bad = Action("click", {"x": 1})  # missing y
    denied = Policy("none").check(bad)
    assert denied.decision is Decision.DENY
    assert "Invalid action" in denied.reason


def test_unknown_mode_rejected():
    with pytest.raises(ValueError):
        Policy("sometimes")
