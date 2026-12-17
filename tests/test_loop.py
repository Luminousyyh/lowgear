import json

from lowgear.actions import Action
from lowgear.demo import DEMO_GOAL, DEMO_TEXT, run_demo
from lowgear.errors import ProviderError
from lowgear.loop import run_task
from lowgear.trace import read_trace
from tests.fakes import FakeBackend, RaisingProvider, SequenceProvider


def start_run(tmp_path, actions, **overrides):
    backend = overrides.pop("backend", FakeBackend())
    provider = overrides.pop("provider", SequenceProvider(list(actions)))
    settings = {
        "goal": "test goal",
        "backend": backend,
        "provider": provider,
        "model": "test-model",
        "out_dir": tmp_path,
    }
    settings.update(overrides)
    result = run_task(**settings)
    return result, backend, provider


def event_types(result):
    return [event["type"] for event in read_trace(result.run_dir)]


def test_dry_run_observes_and_proposes_but_never_executes(tmp_path):
    result, backend, provider = start_run(
        tmp_path,
        [{"action": "click", "x": 10, "y": 20, "reason": "press the button"}],
        live=False,
    )
    assert result.status == "planned"
    assert result.steps == 1
    assert result.exit_code == 0
    assert backend.captures == 1
    assert backend.executed == []
    assert provider.calls == 1
    assert result.report_path is not None and result.report_path.is_file()
    events = read_trace(result.run_dir)
    assert [event["type"] for event in events] == ["run_start", "observation", "action", "run_end"]
    action_event = events[2]
    assert action_event["action"]["action"] == "click"
    assert action_event["action"]["x"] == 10
    assert action_event["policy"]["decision"] == "confirm"
    end = events[-1]
    assert end["status"] == "planned"
    assert "Nothing was executed" in end["summary"]


def test_live_all_mode_confirms_each_action_and_finishes(tmp_path):
    seen = []

    def confirm(action, reason):
        seen.append((action.kind, reason))
        return True

    result, backend, _ = start_run(
        tmp_path,
        [
            {"action": "click", "x": 10, "y": 20},
            {"action": "finish", "summary": "Clicked it."},
        ],
        live=True,
        confirm_mode="all",
        confirm=confirm,
    )
    assert result.status == "finished"
    assert result.steps == 2
    assert result.summary == "Clicked it."
    assert result.exit_code == 0
    assert [action.kind for action, _ in backend.executed] == ["click"]
    assert len(seen) == 1
    assert seen[0][0] == "click"
    events = read_trace(result.run_dir)
    confirmations = [event for event in events if event["type"] == "confirmation"]
    assert confirmations == [
        {**confirmations[0], "step": 1, "approved": True}
    ]
    results = [event for event in events if event["type"] == "result"]
    assert results[0]["ok"] is True
    assert results[1]["output"] == "Finished: Clicked it."


def test_live_without_confirm_callback_declines(tmp_path):
    result, backend, _ = start_run(
        tmp_path,
        [{"action": "click", "x": 10, "y": 20}],
        live=True,
        confirm_mode="all",
    )
    assert result.status == "declined"
    assert result.steps == 0
    assert result.exit_code == 2
    assert backend.executed == []
    events = read_trace(result.run_dir)
    assert any(event["type"] == "confirmation" and event["approved"] is False for event in events)
    assert events[-1]["status"] == "declined"


def test_user_declining_stops_immediately(tmp_path):
    calls = []

    def confirm(action, reason):
        calls.append(action.kind)
        return False

    result, backend, provider = start_run(
        tmp_path,
        [{"action": "click", "x": 10, "y": 20}, {"action": "finish", "summary": "never"}],
        live=True,
        confirm_mode="all",
        confirm=confirm,
    )
    assert result.status == "declined"
    assert backend.executed == []
    assert provider.calls == 1
    assert calls == ["click"]
    assert result.steps == 0
    assert result.exit_code == 2


def test_none_mode_executes_but_redacts_typed_text_on_disk(tmp_path):
    secret = "hunter2-do-not-log"
    result, backend, _ = start_run(
        tmp_path,
        [
            {"action": "type", "text": secret, "reason": "enter the value"},
            {"action": "finish", "summary": "Typed it."},
        ],
        live=True,
        confirm_mode="none",
    )
    assert result.status == "finished"
    assert backend.executed[0][0].args["text"] == secret
    trace_text = (result.run_dir / "trace.jsonl").read_text(encoding="utf-8")
    report_text = result.report_path.read_text(encoding="utf-8")
    assert secret not in trace_text
    assert secret not in report_text
    assert "text_redacted" in trace_text
    action_event = [event for event in read_trace(result.run_dir) if event["type"] == "action"][0]
    assert action_event["action"]["text_redacted"] is True
    assert action_event["action"]["text_length"] == len(secret)
    assert action_event["policy"]["decision"] == "allow"


def test_record_text_opt_in_keeps_text_in_trace(tmp_path):
    result, _, _ = start_run(
        tmp_path,
        [
            {"action": "type", "text": "visible note"},
            {"action": "finish", "summary": "done"},
        ],
        live=True,
        confirm_mode="none",
        record_text=True,
    )
    assert "visible note" in (result.run_dir / "trace.jsonl").read_text(encoding="utf-8")


def test_hard_denied_action_is_not_executed_and_loop_continues(tmp_path):
    result, backend, provider = start_run(
        tmp_path,
        [
            {"action": "key", "keys": "ctrl+alt+delete"},
            {"action": "finish", "summary": "Stopped after refusal."},
        ],
        live=True,
        confirm_mode="none",
    )
    assert result.status == "finished"
    assert result.steps == 2
    assert backend.executed == []
    assert provider.calls == 2
    events = read_trace(result.run_dir)
    actions = [event for event in events if event["type"] == "action"]
    assert actions[0]["policy"]["decision"] == "deny"
    results = [event for event in events if event["type"] == "result"]
    assert results[0]["ok"] is False
    assert "Blocked by policy" in results[0]["output"]
    assert results[1]["ok"] is True


def test_max_steps_is_a_hard_bound(tmp_path):
    result, backend, provider = start_run(
        tmp_path,
        [
            {"action": "click", "x": 1, "y": 2},
            {"action": "click", "x": 3, "y": 4},
            {"action": "click", "x": 5, "y": 6},
        ],
        live=True,
        confirm_mode="none",
        max_steps=2,
    )
    assert result.status == "max_steps"
    assert result.steps == 2
    assert result.exit_code == 3
    assert len(backend.executed) == 2
    assert provider.calls == 2
    end = read_trace(result.run_dir)[-1]
    assert end["type"] == "run_end" and end["status"] == "max_steps"


def test_provider_error_is_recorded_with_a_report(tmp_path):
    result, backend, _ = start_run(
        tmp_path,
        [],
        live=True,
        provider=RaisingProvider(ProviderError("model offline")),
    )
    assert result.status == "error"
    assert result.steps == 0
    assert result.summary == "model offline"
    assert result.exit_code == 1
    assert backend.executed == []
    assert result.report_path.is_file()
    events = read_trace(result.run_dir)
    assert any(event["type"] == "error" and event["message"] == "model offline" for event in events)
    assert events[-1]["status"] == "error"


def test_capture_error_and_execution_error_are_handled(tmp_path):
    capture_result, _, provider = start_run(
        tmp_path / "a",
        [{"action": "finish", "summary": "no"}],
        backend=FakeBackend(fail_capture=True),
    )
    assert capture_result.status == "error"
    assert "no display" in capture_result.summary
    assert provider.calls == 0

    exec_result, backend, _ = start_run(
        tmp_path / "b",
        [{"action": "click", "x": 1, "y": 2}, {"action": "finish", "summary": "done anyway"}],
        backend=FakeBackend(fail_execute=True),
        live=True,
        confirm_mode="none",
    )
    assert exec_result.status == "finished"
    assert len(backend.executed) == 1
    results = [event for event in read_trace(exec_result.run_dir) if event["type"] == "result"]
    assert results[0]["ok"] is False
    assert "simulated input failure" in results[0]["output"]


def test_out_of_bounds_proposal_from_provider_is_an_error(tmp_path):
    result, backend, _ = start_run(
        tmp_path,
        [Action("click", {"x": 99999, "y": 10})],
        live=True,
        confirm_mode="none",
    )
    assert result.status == "error"
    assert "Invalid action" in result.summary
    assert backend.executed == []


def test_keyboard_interrupt_is_recorded_and_returns_130(tmp_path):
    result, _, _ = start_run(
        tmp_path,
        [],
        live=True,
        provider=RaisingProvider(KeyboardInterrupt()),
    )
    assert result.status == "interrupted"
    assert result.exit_code == 130
    assert read_trace(result.run_dir)[-1]["status"] == "interrupted"
    assert result.report_path.is_file()


def test_risky_mode_auto_approves_clicks_without_prompt(tmp_path):
    def confirm(action, reason):
        raise AssertionError("confirm should not be called for a click in risky mode")

    result, backend, _ = start_run(
        tmp_path,
        [{"action": "click", "x": 1, "y": 2}, {"action": "finish", "summary": "done"}],
        live=True,
        confirm_mode="risky",
        confirm=confirm,
    )
    assert result.status == "finished"
    assert len(backend.executed) == 1


def test_stop_requested_at_step_boundary_interrupts_before_capture(tmp_path):
    flag = {"stop": True}
    result, backend, provider = start_run(
        tmp_path,
        [{"action": "finish", "summary": "never"}],
        live=True,
        confirm_mode="none",
        stop_requested=lambda: flag["stop"],
    )
    assert result.status == "interrupted"
    assert result.exit_code == 130
    assert backend.captures == 0
    assert provider.calls == 0
    assert read_trace(result.run_dir)[-1]["status"] == "interrupted"


def test_stop_requested_during_planning_skips_the_proposal(tmp_path):
    flag = {"stop": False}

    class StopAfterPlan(SequenceProvider):
        def plan(self, observation):
            action = super().plan(observation)
            flag["stop"] = True
            return action

    backend = FakeBackend()
    result = run_task(
        goal="stop after plan",
        backend=backend,
        provider=StopAfterPlan([{"action": "click", "x": 1, "y": 2}]),
        model="m",
        live=True,
        confirm_mode="none",
        out_dir=tmp_path,
        stop_requested=lambda: flag["stop"],
    )
    assert result.status == "interrupted"
    assert backend.executed == []
    types = [event["type"] for event in read_trace(result.run_dir)]
    assert "action" not in types
    assert types[-1] == "run_end"


def test_stop_requested_during_confirmation_is_interrupted_not_declined(tmp_path):
    flag = {"stop": False}

    def confirm(action, reason):
        flag["stop"] = True
        return False

    result, backend, _ = start_run(
        tmp_path,
        [{"action": "click", "x": 1, "y": 2}],
        live=True,
        confirm_mode="all",
        confirm=confirm,
        stop_requested=lambda: flag["stop"],
    )
    assert result.status == "interrupted"
    assert backend.executed == []
    assert result.exit_code == 130


def test_observation_callback_receives_frames_and_cannot_break_the_run(tmp_path):
    frames = []

    def on_observation(obs):
        frames.append(obs.image.size)
        raise RuntimeError("preview bug")

    result, _, _ = start_run(
        tmp_path,
        [{"action": "finish", "summary": "done"}],
        live=True,
        confirm_mode="none",
        on_observation=on_observation,
    )
    assert result.status == "finished"
    assert frames == [(1280, 800)]


def test_demo_runs_offline_and_produces_a_visual_report(tmp_path):
    result = run_demo(out_dir=tmp_path)
    assert result.status == "finished"
    assert result.steps == 4
    assert result.report_path == result.run_dir / "report.html"
    events = read_trace(result.run_dir)
    assert events[0]["goal"] == DEMO_GOAL
    assert events[0]["mode"] == "live"
    assert events[0]["provider"] == "scripted"
    observations = [event for event in events if event["type"] == "observation"]
    assert len(observations) == 4
    assert all((result.run_dir / event["screenshot"]).is_file() for event in observations)
    actions = [event["action"] for event in events if event["type"] == "action"]
    assert [action["action"] for action in actions] == ["click", "type", "click", "finish"]
    assert actions[1]["text"] == DEMO_TEXT
    report_html = result.report_path.read_text(encoding="utf-8")
    assert "data:image/jpeg;base64," in report_html
    payload = json.loads(
        report_html.split('<script id="report-data" type="application/json">')[1].split("</script>")[0]
    )
    assert len(payload["steps"]) == 4
    assert all(step.get("screenshot", "").startswith("data:image/jpeg") for step in payload["steps"])
    assert payload["end"]["status"] == "finished"
