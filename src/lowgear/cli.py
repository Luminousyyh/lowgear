"""Command-line entry point for Lowgear."""

from __future__ import annotations

import argparse
import getpass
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
from .modes import MODES, resolve_mode
from .providers import registry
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


def _make_backend(mode: str, stop_flag: threading.Event | None = None):
    if mode == "background":
        from .backends.accessibility import AccessibilityBackend

        return AccessibilityBackend()
    if mode == "guide":
        from .backends.guide import GuideBackend

        return GuideBackend(on_stop=stop_flag.set if stop_flag is not None else None)
    from .backends import load_desktop_backend

    return load_desktop_backend()


def _cmd_run(args: argparse.Namespace) -> int:
    goal = (args.goal or "").strip()
    if args.voice:
        from .voice import capture_voice_goal

        print(f"Listening for {args.voice_seconds:g}s — speak your goal now.", file=sys.stdout, flush=True)
        goal = capture_voice_goal(args.voice_seconds, model=args.stt_model)
        print(f"Goal from voice: {goal}", file=sys.stdout)

    if args.provider:
        provider = registry.build_provider(args.provider, model=args.model, base_url=args.base_url)
    else:
        provider = OpenAICompatibleProvider.from_env(model=args.model, base_url=args.base_url)

    mode = resolve_mode(args.mode, args.live)
    acting = mode != "dry-run"
    stop_flag = threading.Event()
    backend = _make_backend(mode, stop_flag)
    effective_confirm = "none" if mode == "guide" else args.confirm

    hotkey: EmergencyHotkey | None = None
    if acting and not args.no_hotkey:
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
            live=acting,
            confirm_mode=effective_confirm,
            run_mode=mode,
            max_steps=args.max_steps,
            max_width=args.max_width,
            save_screenshots=args.save_screenshots,
            record_text=args.record_text,
            out_dir=args.out,
            confirm=_confirm_callback(sys.stdout) if acting and mode != "guide" else None,
            on_event=_event_printer(sys.stdout),
            stop_requested=stop_flag.is_set,
        )
    finally:
        if hotkey is not None:
            hotkey.stop()
    if args.speak and result.summary:
        try:
            from .tts import Speaker

            Speaker().speak(result.summary)
        except Exception as exc:
            print(f"lowgear: warning: could not speak the summary: {exc}", file=sys.stderr)
    _print_footer(result, live=acting, stream=sys.stdout)
    return result.exit_code


def _cmd_models(args: argparse.Namespace) -> int:
    rows = registry.status_rows()
    widths = {"vendor": 18, "base_url": 38, "model": 22, "key": 30}
    header = f"{'PROVIDER':<18} {'BASE URL':<38} {'DEFAULT MODEL':<22} {'CREDENTIAL':<30} CAPABILITIES"
    print(header)
    print("-" * len(header))
    for row in rows:
        print(
            f"{row['vendor']:<18} {row['base_url']:<38} {row['model']:<22} {row['key']:<30} {row['capabilities']}"
        )
    print("\nUse a provider string like `deepseek:deepseek-flash`, `openai:<vision-model>`, `chatgpt:`, or `ollama:<model>`.")
    return 0


def _cmd_auth(args: argparse.Namespace) -> int:
    from . import auth

    action = args.auth_command
    if action == "set-key":
        try:
            key = getpass.getpass(f"API key for {args.provider} (hidden): ")
            auth.set_key(args.provider, key)
        except LowgearError as exc:
            print(f"lowgear: error: {exc}", file=sys.stderr)
            return 1
        print(f"Stored the {args.provider} key in the system credential store.")
        return 0
    if action == "clear":
        print("Removed." if auth.clear_key(args.provider) else "No stored key was removed.")
        return 0
    if action == "login":
        if args.target != "codex":
            print("lowgear: error: only `codex` is supported for account login right now.", file=sys.stderr)
            return 1
        try:
            code = auth.codex_login(device=args.device)
        except LowgearError as exc:
            print(f"lowgear: error: {exc}", file=sys.stderr)
            return 1
        status = auth.codex_status()
        print(f"Codex status: {'logged in' if status.logged_in else 'not logged in'} — {status.detail}")
        return code
    # status
    for vendor in ("openai", "deepseek", "openrouter", "openai-compatible", "openai-realtime"):
        info = auth.key_status(vendor)
        print(f"{vendor:<18} {'configured' if info.configured else 'not set':<12} {info.source}")
    codex = auth.codex_status()
    print(f"{'codex':<18} {('logged in' if codex.logged_in else ('installed' if codex.installed else 'not found')):<12} {codex.detail}")
    return 0


def _cmd_live(args: argparse.Namespace) -> int:
    mode = resolve_mode(args.mode, False)
    if mode == "dry-run":
        print("lowgear: error: live voice needs --mode drive, background, or guide.", file=sys.stderr)
        return 1
    stop_flag = threading.Event()
    hotkey: EmergencyHotkey | None = None
    if not args.no_hotkey:
        try:
            hotkey = EmergencyHotkey(stop_flag.set)
            hotkey.start()
        except Exception as exc:
            print(f"lowgear: warning: global double-Esc stop unavailable: {exc}", file=sys.stderr)

    def show(event: dict[str, Any]) -> None:
        kind = event.get("type")
        if kind in {"user_text", "speech_started", "listening"}:
            print(f"\n[{kind}] {event.get('text', '')}".rstrip(), file=sys.stdout, flush=True)
        elif kind == "assistant_text":
            print(f"lowgear: {event.get('text')}", file=sys.stdout, flush=True)
        elif kind == "action":
            print(f"  action   {_describe_action((event.get('action') or {}))}", file=sys.stdout, flush=True)
            if (event.get("action") or {}).get("reason"):
                print(f"           why: {event['action']['reason']}", file=sys.stdout, flush=True)
        elif kind == "policy":
            print(f"  policy   {event.get('decision')} — {event.get('reason')}", file=sys.stdout, flush=True)
        elif kind == "result":
            print(f"  result   [{'ok' if event.get('ok') else 'failed'}] {event.get('output')}", file=sys.stdout, flush=True)
        elif kind == "finish":
            print(f"  finished: {event.get('summary')}", file=sys.stdout, flush=True)
        elif kind == "turn_done":
            print(f"  turn     {event.get('status')}: {event.get('summary')}", file=sys.stdout, flush=True)
        elif kind == "error":
            print(f"  error    {event.get('message')}", file=sys.stderr, flush=True)
        elif kind == "speak":
            print(f"lowgear (speaking): {event.get('text')}", file=sys.stdout, flush=True)

    try:
        if args.engine == "realtime":
            from .live.audio import MicStream, PCMPlayer
            from .live.realtime import OpenAIRealtimeSession, RealtimeSettings
            from .policy import Policy

            backend = _make_backend(mode, stop_flag)
            try:
                mic = MicStream().open()
                player = PCMPlayer()
            except Exception as exc:
                raise LowgearError(str(exc)) from exc
            settings = RealtimeSettings()
            session = OpenAIRealtimeSession(
                backend=backend,
                settings=settings,
                policy=Policy(args.confirm, run_mode=mode),
                confirm=_confirm_callback(sys.stdout),
                on_event=show,
                stop_requested=stop_flag.is_set,
                mic=mic,
                player=player,
            )
            try:
                status = session.run()
            finally:
                mic.close()
                player.close()
            print(f"\nlive session: {status}")
            return 0
        if args.engine == "fallback":
            from .live.audio import record_utterance
            from .live.fallback import FallbackVoiceSession
            from .tts import Speaker
            from .voice import transcribe_wav

            if args.provider:
                provider = registry.build_provider(args.provider, model=args.model, base_url=args.base_url)
            else:
                provider = OpenAICompatibleProvider.from_env(model=args.model, base_url=args.base_url)
            speaker = Speaker() if not args.no_speak else None
            session = FallbackVoiceSession(
                backend=_make_backend(mode, stop_flag),
                provider=provider,
                model=provider.model,
                mode=mode,
                confirm_mode=args.confirm,
                confirm=_confirm_callback(sys.stdout),
                on_event=show,
                stop_requested=stop_flag.is_set,
                recorder=lambda: record_utterance(),
                transcriber=lambda wav: transcribe_wav(wav),
                speaker=speaker,
                out_dir=args.out,
                max_turns=args.max_turns,
            )
            status = session.run()
            print(f"\nlive session: {status}")
            return 0
        print(f"lowgear: error: unknown engine {args.engine!r}.", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        stop_flag.set()
        print("\nlive session interrupted.")
        return 130
    finally:
        if hotkey is not None:
            hotkey.stop()


def _cmd_mcp(args: argparse.Namespace) -> int:
    from .mcp_server import McpServer

    server = McpServer(allow_live=args.allow_live, confirm_mode=args.confirm, out_dir=args.out)
    if args.http:
        host, _, port_text = args.http.partition(":")
        host = host or "127.0.0.1"
        try:
            port = int(port_text) if port_text else 8766
        except ValueError:
            print("lowgear: error: --http must look like 127.0.0.1:8766", file=sys.stderr)
            return 1
        token = args.token or __import__("os").environ.get("LOWGEAR_MCP_TOKEN", "")
        print(f"Lowgear MCP HTTP listening on http://{host}:{port}/mcp (bearer token required)")
        return server.serve_http(host, port, token)
    return server.serve_stdio()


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
    run.add_argument("--mode", choices=MODES, help="dry-run, drive, background, or guide (default: dry-run; --live means drive)")
    run.add_argument(
        "--provider",
        help="provider string: deepseek:<model>, openai:<model>, chatgpt:, ollama:<model>, etc.",
    )
    run.add_argument("--speak", action="store_true", help="speak the final summary with system TTS")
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

    models = subparsers.add_parser("models", help="list providers, endpoints, credentials, and capabilities")
    models.set_defaults(func=_cmd_models)

    auth = subparsers.add_parser("auth", help="manage API keys and Codex / ChatGPT account login")
    auth_sub = auth.add_subparsers(dest="auth_command", required=True)
    set_key = auth_sub.add_parser("set-key", help="store an API key in the OS credential store")
    set_key.add_argument("provider", choices=("openai", "deepseek", "openrouter", "openai-compatible", "openai-realtime"))
    clear_key = auth_sub.add_parser("clear", help="remove a stored API key")
    clear_key.add_argument("provider", choices=("openai", "deepseek", "openrouter", "openai-compatible", "openai-realtime"))
    login = auth_sub.add_parser("login", help="sign in with an account provider")
    login.add_argument("target", choices=("codex",))
    login.add_argument("--device", action="store_true", help="use the Codex device-code login flow")
    auth_sub.add_parser("status", help="show credential and Codex login status")
    auth.set_defaults(func=_cmd_auth)

    live = subparsers.add_parser("live", help="continuous live voice session (Realtime or fallback)")
    live.add_argument("--engine", choices=("realtime", "fallback"), default="realtime")
    live.add_argument("--mode", choices=("drive", "background", "guide"), default="drive")
    live.add_argument("--confirm", choices=("all", "risky", "none"), default="risky")
    live.add_argument("--provider", help="planner provider for --engine fallback, e.g. deepseek:deepseek-chat or chatgpt:")
    live.add_argument("--model", help="model override")
    live.add_argument("--base-url", help="OpenAI-compatible base URL")
    live.add_argument("--no-speak", action="store_true", help="fallback: do not speak summaries")
    live.add_argument("--no-hotkey", action="store_true", help="disable the global double-Esc stop")
    live.add_argument("--max-turns", type=int, default=None, help="fallback: stop after this many turns")
    live.add_argument("--out", default="runs", help="run output directory")
    live.set_defaults(func=_cmd_live)

    mcp = subparsers.add_parser("mcp", help="MCP server for other agents (stdio, or loopback HTTP)")
    mcp.add_argument("--allow-live", action="store_true", help="allow drive/background tools to execute input")
    mcp.add_argument("--confirm", choices=("all", "risky", "none"), default="risky")
    mcp.add_argument("--http", help="serve loopback HTTP instead of stdio, e.g. 127.0.0.1:8766")
    mcp.add_argument("--token", help="bearer token for HTTP (or set LOWGEAR_MCP_TOKEN)")
    mcp.add_argument("--out", default="runs")
    mcp.set_defaults(func=_cmd_mcp)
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
        if args.live and args.mode and args.mode != "drive":
            parser.error("--live is an alias for --mode drive; use one or the other")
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
