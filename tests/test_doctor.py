from lowgear.doctor import Check, _check_module, checks_passed, format_checks


def test_format_checks_and_exit_logic():
    checks = [Check("A", "ok", "fine"), Check("B", "warn", "meh")]
    text = format_checks(checks)
    assert "[ OK ] A" in text
    assert "[WARN] B" in text
    assert checks_passed(checks) is True
    assert checks_passed(checks + [Check("C", "fail", "broken")]) is False
    assert "[FAIL] C" in format_checks(checks + [Check("C", "fail", "broken")])


def test_missing_module_is_reported_as_failure():
    check = _check_module("Definitely missing", "lowgear_no_such_module_xyz")
    assert check.status == "fail"
    assert "not importable" in check.detail
