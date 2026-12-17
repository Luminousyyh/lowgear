import io

import pytest

from lowgear.cli import _describe_action, _event_printer, main
from lowgear.doctor import Check


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in ("LOWGEAR_MODEL", "LOWGEAR_BASE_URL", "LOWGEAR_API_KEY"):
        monkeypatch.delenv(name, raising=False)


def test_demo_command_creates_run_and_report(tmp_path, capsys):
    assert main(["demo", "--out", str(tmp_path)]) == 0
    output = capsys.readouterr().out
    assert "Demo complete" in output
    assert "Report:" in output
    run_dirs = [path for path in tmp_path.iterdir() if path.is_dir()]
    assert len(run_dirs) == 1
    assert (run_dirs[0] / "trace.jsonl").is_file()
    assert (run_dirs[0] / "report.html").is_file()
    assert len(list((run_dirs[0] / "shots").glob("*.jpg"))) == 4


def test_report_command_rebuilds_html(tmp_path, capsys):
    assert main(["demo", "--out", str(tmp_path)]) == 0
    capsys.readouterr()
    run_dir = next(path for path in tmp_path.iterdir() if path.is_dir())
    report = run_dir / "report.html"
    report.unlink()
    assert main(["report", str(run_dir)]) == 0
    assert report.is_file()
    assert "Report:" in capsys.readouterr().out


def test_report_command_missing_run_is_a_clean_error(tmp_path, capsys):
    assert main(["report", str(tmp_path / "nope")]) == 1
    err = capsys.readouterr().err
    assert "lowgear: error:" in err
    assert "No trace found" in err


def test_run_without_model_is_a_clean_error(capsys):
    assert main(["run", "open notepad"]) == 1
    err = capsys.readouterr().err
    assert "LOWGEAR_MODEL" in err
    assert "Traceback" not in err


def test_run_with_openai_defaults_without_key_is_a_clean_error(monkeypatch, capsys):
    monkeypatch.setenv("LOWGEAR_MODEL", "some-vision-model")
    assert main(["run", "open notepad"]) == 1
    err = capsys.readouterr().err
    assert "LOWGEAR_API_KEY" in err


def test_run_rejects_bad_step_and_width_values(capsys):
    with pytest.raises(SystemExit) as raised:
        main(["run", "x", "--max-steps", "0"])
    assert raised.value.code == 2
    assert "--max-steps" in capsys.readouterr().err

    with pytest.raises(SystemExit) as raised:
        main(["run", "x", "--max-width", "100"])
    assert raised.value.code == 2
    assert "640" in capsys.readouterr().err

    with pytest.raises(SystemExit) as raised:
        main(["run", "   "])
    assert raised.value.code == 2

    with pytest.raises(SystemExit) as raised:
        main(["run", "--voice", "some goal"])
    assert raised.value.code == 2
    assert "either GOAL or --voice" in capsys.readouterr().err

    with pytest.raises(SystemExit) as raised:
        main(["run"])
    assert raised.value.code == 2

    with pytest.raises(SystemExit) as raised:
        main(["run", "x", "--voice-seconds", "99"])
    assert raised.value.code == 2


def test_app_command_delegates_to_control_desk(monkeypatch):
    seen = []

    def fake_run_app(initial_goal=""):
        seen.append(initial_goal)
        return 0

    monkeypatch.setattr("lowgear.app.run_app", fake_run_app)
    assert main(["app", "--goal", "open notepad"]) == 0
    assert seen == ["open notepad"]


def test_version_and_help_exit_cleanly(capsys):
    with pytest.raises(SystemExit) as raised:
        main(["--version"])
    assert raised.value.code == 0
    from lowgear import __version__

    assert f"lowgear {__version__}" in capsys.readouterr().out
    with pytest.raises(SystemExit) as raised:
        main(["--help"])
    assert raised.value.code == 0
    assert "run" in capsys.readouterr().out


def test_doctor_command_uses_checks(monkeypatch, capsys):
    monkeypatch.setattr("lowgear.cli.run_checks", lambda: [Check("X", "ok", "fine")])
    assert main(["doctor"]) == 0
    assert "[ OK ] X" in capsys.readouterr().out

    monkeypatch.setattr("lowgear.cli.run_checks", lambda: [Check("X", "warn", "meh"), Check("Y", "fail", "bad")])
    assert main(["doctor"]) == 1
    assert "[FAIL] Y" in capsys.readouterr().out


def test_describe_action_and_event_printer_handle_redaction(capsys):
    assert _describe_action({"action": "click", "x": 1, "y": 2}) == "click at (1, 2)"
    assert "redacted" in _describe_action({"action": "type", "text_redacted": True, "text_length": 9})
    assert _describe_action({"action": "key", "keys": "ctrl+s"}) == "key ctrl+s"
    assert _describe_action({"action": "finish", "summary": "done"}) == "finish: done"

    stream = io.StringIO()
    show = _event_printer(stream)
    show({"type": "run_start", "version": "0.1.0", "mode": "dry-run", "model": "m", "backend": "fake"})
    show({"type": "action", "step": 1, "action": {"action": "type", "text_redacted": True, "text_length": 3, "reason": "why"}})
    show({"type": "run_end", "status": "planned", "summary": "Dry run: proposed type. Nothing was executed."})
    out = stream.getvalue()
    assert "dry run" in out
    assert "type <redacted text, 3 chars>" in out
    assert "why: why" in out
