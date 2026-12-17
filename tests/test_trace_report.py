import json
import re

import pytest
from PIL import Image

from lowgear.actions import parse_action
from lowgear.errors import TraceError
from lowgear.report import build_report_data, render_report, write_report
from lowgear.trace import RunTrace, make_run_dir, read_trace, redact_action


def test_make_run_dir_is_unique_and_slugged(tmp_path):
    first = make_run_dir(tmp_path, "Open Notepad & type: hello!")
    second = make_run_dir(tmp_path, "Open Notepad & type: hello!")
    assert first != second
    assert "open-notepad-type-hello" in first.name
    assert first.is_dir() and second.is_dir()
    unicode_dir = make_run_dir(tmp_path, "打开记事本")
    assert unicode_dir.name.endswith("-run")


def test_redact_action_hides_typed_text_by_default():
    action = parse_action({"action": "type", "text": "hunter2", "reason": "enter it"})
    hidden = redact_action(action)
    assert hidden["text_redacted"] is True
    assert hidden["text_length"] == 7
    assert "text" not in hidden
    assert "hunter2" not in json.dumps(hidden)
    shown = redact_action(action, record_text=True)
    assert shown["text"] == "hunter2"


def test_trace_roundtrip_and_read_errors(tmp_path):
    run_dir = tmp_path / "run"
    with RunTrace(run_dir) as trace:
        trace.start(goal="g", mode="dry-run")
        trace.log("note", value=1)
    events = read_trace(run_dir)
    assert [event["type"] for event in events] == ["run_start", "note"]
    assert events[1]["value"] == 1

    assert read_trace(run_dir / "trace.jsonl") == events

    with pytest.raises(TraceError, match="No trace found"):
        read_trace(tmp_path / "missing")
    empty = tmp_path / "empty"
    empty.mkdir()
    (empty / "trace.jsonl").write_text("\n", encoding="utf-8")
    with pytest.raises(TraceError, match="empty"):
        read_trace(empty)
    broken = tmp_path / "broken"
    broken.mkdir()
    (broken / "trace.jsonl").write_text('{"type": "x"}\nnot json\n', encoding="utf-8")
    with pytest.raises(TraceError, match="not valid JSON"):
        read_trace(broken)


def test_report_embeds_screenshot_and_escapes_model_output(tmp_path):
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    with RunTrace(run_dir, save_screenshots=True) as trace:
        trace.start(
            version="0.1.0",
            goal="</script><script>alert('goal')</script>",
            mode="live",
            confirm="all",
            model="test-model",
            provider="test",
            backend="fake",
        )
        shot = trace.save_screenshot(1, Image.new("RGB", (64, 48), (200, 100, 50)))
        trace.log("observation", step=1, image_width=64, image_height=48, screenshot=shot)
        trace.log(
            "action",
            step=1,
            action={"action": "type", "text": "<img src=x onerror=alert(1)>", "reason": "r"},
            policy={"decision": "confirm", "reason": "all mode"},
        )
        trace.log("confirmation", step=1, approved=True)
        trace.log("result", step=1, ok=True, output="Typed <b>7</b> characters.")
        trace.log("run_end", status="finished", steps=1, summary="Done safely.")

    events = read_trace(run_dir)
    data = build_report_data(events, run_dir)
    assert data["steps"][0]["screenshot"].startswith("data:image/jpeg;base64,")
    assert data["meta"]["goal"].startswith("</script>")
    html_text = render_report(events, run_dir)
    assert "</script><script>alert('goal')</script>" not in html_text
    assert "\\u003c/script>" in html_text
    blob = re.search(r'<script id="report-data" type="application/json">(.*?)</script>', html_text, re.S)
    assert blob is not None
    parsed = json.loads(blob.group(1))
    assert parsed["meta"]["goal"].startswith("</script>")
    assert parsed["steps"][0]["action"]["text"].startswith("<img")
    assert "report-data" in html_text
    assert "http://" not in html_text

    output = write_report(run_dir)
    assert output == run_dir / "report.html"
    assert output.read_text(encoding="utf-8") == html_text


def test_report_without_screenshots_or_steps(tmp_path):
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    with RunTrace(run_dir) as trace:
        trace.start(version="0.1.0", goal="No display", mode="dry-run", confirm="all")
        trace.log("error", message="screen capture failed")
        trace.log("run_end", status="error", steps=0, summary="screen capture failed")
    html_text = render_report(read_trace(run_dir), run_dir)
    blob = json.loads(
        re.search(r'<script id="report-data" type="application/json">(.*?)</script>', html_text, re.S).group(1)
    )
    assert blob["end"]["status"] == "error"
    assert blob["steps"] == []
    assert "screen capture failed" in blob["end"]["summary"]


def test_screenshot_path_escape_is_ignored(tmp_path):
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    secret = tmp_path / "outside.jpg"
    Image.new("RGB", (8, 8), (1, 2, 3)).save(secret, format="JPEG")
    events = [
        {"type": "run_start", "goal": "g"},
        {"type": "observation", "step": 1, "screenshot": "../outside.jpg"},
        {"type": "run_end", "status": "finished", "steps": 1, "summary": "s"},
    ]
    data = build_report_data(events, run_dir)
    assert "screenshot" not in data["steps"][0]
