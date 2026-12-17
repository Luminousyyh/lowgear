"""Command-line entry point for Lowgear."""

from __future__ import annotations

import argparse
import sys
import threading
import webbrowser
from pathlib import Path
from typing import Any, Callable, TextIO

from . import __version__
from .actions import Action
from .demo import run_demo
from .doctor import checks_passed, format_checks, run_checks
from .errors import LowgearError, ProviderError
from .hotkeys import EmergencyHotkey
from .loop import MAX_STEPS_LIMIT, RunResult, run_task
from .providers.openai_compatible import OpenAICompatibleProvider
from .report import write_report

DESCRIPTION = "Lowgear: a desktop agent that looks, proposes, asks, then acts."


def _describe_action(data: dict[str, Any]) -> str:
    kind = str(data.get("action", "action"))
    if "x" in data and "y" in data:
        return f"{kind} at ({data['x']}, {data['y']})"
    if kind == "drag":
        return f"drag ({data.get('x1')}, {data.get('y1')}) -> ({data.get('x2')}, {data.get('y2')})"
    if kind == "scroll":
        return f"scroll {data.get('direction')} {data.get('amount', 3)} at ({data.get('x')}, {data.get('y')})"
    if kind == "type":
        if data.get("text_redacted"):
            return f"type <redacted text, {data.get('text_length', 0)} chars>"
        text = str(data.get("text", ""))
        preview = text if len(text) <= 50 else text[:47] + "..."
        return f"type {preview!r}"
    if kind == "key":
        return f"key {data.get('keys')}"
    if kind == "wait":
        return f"wait {data.get('seconds', 0.5)}s"
    if kind == "finish":
        return f"finish: {data.get('summary', '')}"
    return kind


def _event_printer(stream: TextIO) -> Callable[[dict[str, Any]], None]:
    def show(event: dict[str, Any]) -> None:
        kind = event.get("type")
        if kind == "run_start":
            mode = "live" if event.get("mode") == "live" else "dry run"
            print(
                f"lowgear {event.get('version')} · {mode} · model {event.get('model')} · "
                f"backend {event.get('backend')}",
                file=stream,
            )
        elif kind == "observation":
            print(
                f"\nStep {event.get('step')}: observed {event.get('image_width')}x"
                f"{event.get('image_height')} screenshot",
                file=stream,
            )
        elif kind == "action":
            action = event.get("action") or {}
            print(f"  propose  {_describe_action(action)}", file=stream)
            reason = action.get("reason")
            if reason:
                print(f"           why: {reason}", file=stream)
        elif kind == "confirmation":
            state = "approved" if event.get("approved") else "declined"
            print(f"  gate     {state}", file=stream)
        elif kind == "result":
            mark = "ok" if event.get("ok") else "failed"
            print(f"  result   [{mark}] {event.get('output')}", file=stream)
        elif kind == "error":
            print(f"  error    {event.get('message')}", file=stream)
        elif kind == "run_end":
            print(f"\n{event.get('status')}: {event.get('summary')}", file=stream)

    return show


def _confirm_callback(stream: TextIO) -> Callable[[Action, str], bool]:
    def ask(action: Action, policy_reason: str) -> bool:
        try:
            interactive = sys.stdin.isatty()
        except Exception:
            interactive = False
        if not interactive:
            print(
                "  gate     stdin is not interactive, so this step is treated as declined",
                file=stream,
            )
            return False
        print(f"  gate     {policy_reason}", file=stream)
        print(f"           {action.brief()}", file=stream)
        try:
            answer = input("  Execute this step? [y/N] ")
        except EOFError:
            return False
        return answer.strip().lower() in {"y", "yes"}

    return ask


def _cmd_run(args: argparse.Namespace) -> int:
    goal = (args.goal or "").strip()
    if args.voice:
        from .voice import capture_voice_goal

        print(f"Listening for {args.voice_seconds:g}s — speak your goal now.", file=sys.stdout, flush=True)
        goal = capture_voice_goal(args.voice_seconds, model=args.stt_model)
        print(f"Goal from voice: {goal}", file=sys.stdout)

    try:
        provider = OpenAICompatibleProvider.from_env(
            model=args.model,
            base_url=args.base_url,
        )
    except ProviderError as exc:
        print(f"lowgear: error: {exc}", file=sys.stderr)
        return 1

    from .backends import load_desktop_backend

    backend = load_desktop_backend()
    stop_flag = threading.Event()
    hotkey: EmergencyHotkey | None = None
    if args.live and not args.no_hotkey:
        try:
            hotkey = EmergencyHotkey(stop_flag.set)
            hotkey.start()
            print("Emergency stop: double-tap Esc anywhere, or press Ctrl+C in this terminal.", file=sys.stdout)
        except Exception as exc:
            hotkey = None
            print(
                f"lowgear: warning: global double-Esc stop unavailable ({exc}). "
                "Ctrl+C still interrupts between steps.",
                file=sys.stderr,
            )
    try:
        result = run_task(
            goal=goal,
            backend=backend,
            provider=provider,
            model=provider.model,
            live=args.live,
            confirm_mode=args.confirm,
            max_steps=args.max_steps,
            max_width=args.max_width,
            save_screenshots=args.save_screenshots,
            record_text=args.record_text,
            out_dir=args.out,
            confirm=_confirm_callback(sys.stdout) if args.live else None,
            on_event=_event_printer(sys.stdout),
            stop_requested=stop_flag.is_set,
        )
    finally:
        if hotkey is not None:
            hotkey.stop()
    _print_footer(result, live=args.live, stream=sys.stdout)
    return result.exit_code


def _print_footer(result: RunResult, *, live: bool, stream: TextIO) -> None:
    if not live:
        print(
            "\nDry run: nothing was executed. Nothing was sent to the desktop. "
            "Add --live to act after approval.",
            file=stream,
        )
    if result.report_path:
        print(f"Report: {result.report_path}", file=stream)
    print(f"Trace:  {result.run_dir / 'trace.jsonl'}", file=stream)


def _cmd_demo(args: argparse.Namespace) -> int:
    result = run_demo(out_dir=args.out, on_event=_event_printer(sys.stdout))
    print("\nDemo complete: no network and no real input were used.", file=sys.stdout)
    if result.report_path:
        print(f"Report: {result.report_path}", file=sys.stdout)
    print(f"Trace:  {result.run_dir / 'trace.jsonl'}", file=sys.stdout)
    return result.exit_code


def _cmd_report(args: argparse.Namespace) -> int:
    output = write_report(args.run_dir)
    print(f"Report: {output}")
    if args.open:
        webbrowser.open(output.resolve().as_uri())
    return 0


def _cmd_doctor(_args: argparse.Namespace) -> int:
    checks = run_checks()
    print(format_checks(checks))
    print("\nDoctor only inspected the environment; it did not move the mouse or type.")
    return 0 if checks_passed(checks) else 1


def _cmd_app(args: argparse.Namespace) -> int:
    from .app import run_app

    return run_app(initial_goal=args.goal or "")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="lowgear",
        description=DESCRIPTION,
        epilog="Run `lowgear demo` for an offline tour, or read docs/safety.md before `--live`.",
    )
    parser.add_argument("--version", action="version", version=f"lowgear {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run = subparsers.add_parser("run", help="plan, and with --live carry out, a desktop goal")
    run.add_argument("goal", nargs="?", help="what you want done, in plain language")
    run.add_argument(
        "--live",
        action="store_true",
        help="actually send input; without this flag Lowgear only proposes one step",
    )
    run.add_argument(
        "--voice",
        action="store_true",
        help="record a short spoken goal and transcribe it (needs the 'voice' extra)",
    )
    run.add_argument(
        "--voice-seconds",
        type=_voice_seconds,
        default=5.0,
        help="microphone recording length for --voice, 1-15 (default: 5)",
    )
    run.add_argument(
        "--stt-model",
        help="speech-to-text model for --voice (or set LOWGEAR_STT_MODEL; default: whisper-1)",
    )
    run.add_argument(
        "--no-hotkey",
        action="store_true",
        help="do not start the global double-Esc emergency stop in --live",
    )
    run.add_argument(
        "--confirm",
        choices=("all", "risky", "none"),
        default="all",
        help="which live actions need approval (default: all)",
    )
    run.add_argument("--model", help="vision-capable model name (or set LOWGEAR_MODEL)")
    run.add_argument("--base-url", help="OpenAI-compatible API base URL (or set LOWGEAR_BASE_URL)")
    run.add_argument(
        "--max-steps",
        type=int,
        default=15,
        help=f"hard step limit, 1-{MAX_STEPS_LIMIT} (default: 15)",
    )
    run.add_argument(
        "--max-width",
        type=_image_width,
        default=1280,
        help="width of the screenshot sent to the model, 640-1920 (default: 1280)",
    )
    run.add_argument("--out", default="runs", help="directory for traces and reports (default: runs)")
    run.add_argument(
        "--save-screenshots",
        action="store_true",
        help="store annotated screenshots in the trace (off by default)",
    )
    run.add_argument(
        "--record-text",
        action="store_true",
        help="record typed text in the trace instead of redacting it (off by default)",
    )
    run.set_defaults(func=_cmd_run)

    demo = subparsers.add_parser("demo", help="run the offline simulated demo (no network, no input)")
    demo.add_argument("--out", default="runs", help="directory for the demo trace (default: runs)")
    demo.set_defaults(func=_cmd_demo)

    report = subparsers.add_parser("report", help="build the HTML report for an existing run")
    report.add_argument("run_dir", help="run directory containing trace.jsonl")
    report.add_argument("--open", action="store_true", help="open the report in the default browser")
    report.set_defaults(func=_cmd_report)

    doctor = subparsers.add_parser("doctor", help="check dependencies, display capture, and model config")
    doctor.set_defaults(func=_cmd_doctor)

    app_cmd = subparsers.add_parser("app", help="open the Lowgear control desk (native window)")
    app_cmd.add_argument("--goal", help="prefill the goal field")
    app_cmd.set_defaults(func=_cmd_app)
    return parser


def _image_width(value: str) -> int:
    number = int(value)
    if not 640 <= number <= 1920:
        raise argparse.ArgumentTypeError("must be between 640 and 1920")
    return number


def _voice_seconds(value: str) -> float:
    try:
        number = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be a number between 1 and 15") from exc
    if not 1.0 <= number <= 15.0:
        raise argparse.ArgumentTypeError("must be between 1 and 15")
    return number


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "run":
        if not 1 <= args.max_steps <= MAX_STEPS_LIMIT:
            parser.error(f"--max-steps must be between 1 and {MAX_STEPS_LIMIT}")
        if args.voice and args.goal is not None:
            parser.error("pass either GOAL or --voice, not both")
        if not args.voice and not (args.goal and args.goal.strip()):
            parser.error("provide a GOAL, or use --voice to speak it")
    try:
        return int(args.func(args))
    except LowgearError as exc:
        print(f"lowgear: error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nlowgear: interrupted.", file=sys.stderr)
        return 130


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
