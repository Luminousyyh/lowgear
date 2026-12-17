"""A dependency-free MCP server (stdio, optional loopback HTTP) for Lowgear."""

from __future__ import annotations

import base64
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable

from . import __version__
from .errors import LowgearError
from .loop import run_task
from .modes import MODES
from .observe import prepare_image
from .policy import CONFIRM_MODES
from .providers import registry

PROTOCOL_VERSION = "2024-11-05"

TOOLS = [
    {
        "name": "lowgear_status",
        "description": "Show whether a Lowgear run is active and which modes are enabled.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "lowgear_list_modes",
        "description": "List Lowgear's execution modes and what each one does.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "lowgear_observe",
        "description": "Capture the primary screen and return metadata plus an annotated screenshot. Never sends input.",
        "inputSchema": {"type": "object", "properties": {"max_width": {"type": "integer", "minimum": 640, "maximum": 1920}}},
    },
    {
        "name": "lowgear_run_task",
        "description": "Run one goal in dry-run, guide, background, or drive mode. Live modes require the server to be started with --allow-live.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "mode": {"type": "string", "enum": list(MODES)},
                "provider": {"type": "string", "description": "Optional provider string, e.g. deepseek:deepseek-chat or chatgpt:"},
                "max_steps": {"type": "integer", "minimum": 1, "maximum": 50},
            },
            "required": ["text"],
        },
    },
    {
        "name": "lowgear_stop",
        "description": "Request a stop of the currently active run.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _text(text: str, error: bool = False) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": text}], "isError": error}


class McpServer:
    def __init__(
        self,
        *,
        allow_live: bool = False,
        confirm_mode: str = "risky",
        out_dir: str | Path = "runs",
        backend_factory: Callable[[str], Any] | None = None,
        provider_factory: Callable[[str | None], Any] | None = None,
    ) -> None:
        if confirm_mode not in CONFIRM_MODES:
            raise ValueError(f"Unknown confirm mode {confirm_mode!r}")
        self.allow_live = allow_live
        self.confirm_mode = confirm_mode
        self.out_dir = out_dir
        self._backend_factory = backend_factory or self._default_backend
        self._provider_factory = provider_factory or (lambda spec: registry.build_provider(spec))
        self._lock = threading.Lock()
        self._running = False
        self._stop_flag = threading.Event()
        self._last: dict[str, Any] | None = None

    def _default_backend(self, mode: str):
        from .backends import load_desktop_backend

        if mode == "background":
            from .backends.accessibility import AccessibilityBackend

            return AccessibilityBackend()
        if mode == "guide":
            from .backends.guide import GuideBackend

            return GuideBackend()
        return load_desktop_backend()

    # ---------- tools ----------

    def _tool_status(self, _args: dict) -> dict:
        return _text(json.dumps({
            "version": __version__,
            "running": self._running,
            "allow_live": self.allow_live,
            "confirm_mode": self.confirm_mode,
            "modes": list(MODES),
            "last": self._last,
        }, ensure_ascii=False))

    def _tool_modes(self, _args: dict) -> dict:
        data = [
            {"mode": "dry-run", "live": False, "description": "Observe and propose one step; no input is sent."},
            {"mode": "guide", "live": False, "description": "Draw click/type annotations on screen; never sends input."},
            {"mode": "background", "live": True, "description": "Act through UI Automation element actions without moving the pointer."},
            {"mode": "drive", "live": True, "description": "Real mouse and keyboard input."},
        ]
        return _text(json.dumps(data, ensure_ascii=False))

    def _tool_observe(self, args: dict) -> dict:
        max_width = int(args.get("max_width") or 1280)
        if not 640 <= max_width <= 1920:
            return _text("max_width must be between 640 and 1920.", error=True)
        try:
            backend = self._backend_factory("dry-run")
            capture = backend.capture()
            image, jpeg = prepare_image(capture.image, max_width=max_width)
        except Exception as exc:
            return _text(f"Observation failed: {exc}", error=True)
        meta = {
            "screen": list(capture.screen_size),
            "image": list(image.size),
            "cursor": list(capture.cursor) if capture.cursor else None,
            "view": getattr(capture, "view", "") or "",
        }
        return {
            "content": [
                {"type": "text", "text": json.dumps(meta, ensure_ascii=False)},
                {"type": "image", "data": base64.b64encode(jpeg).decode("ascii"), "mimeType": "image/jpeg"},
            ],
            "isError": False,
        }

    def _tool_run(self, args: dict) -> dict:
        text = str(args.get("text") or "").strip()
        if not text:
            return _text("text is required.", error=True)
        mode = str(args.get("mode") or "dry-run").lower()
        if mode not in MODES:
            return _text(f"Unknown mode {mode!r}.", error=True)
        if mode in {"drive", "background"} and not self.allow_live:
            return _text("Live modes are disabled. Restart the MCP server with --allow-live to permit input.", error=True)
        max_steps = int(args.get("max_steps") or 10)
        if not 1 <= max_steps <= 50:
            return _text("max_steps must be between 1 and 50.", error=True)
        if not self._lock.acquire(blocking=False):
            return _text("Another Lowgear run is active. Wait or call lowgear_stop.", error=True)
        self._running = True
        self._stop_flag = threading.Event()
        try:
            provider = self._provider_factory(args.get("provider") or None)
            model = getattr(provider, "model", "unknown")
            backend = self._backend_factory(mode)
            result = run_task(
                goal=text,
                backend=backend,
                provider=provider,
                model=model,
                live=mode != "dry-run",
                confirm_mode="none" if mode == "guide" else self.confirm_mode,
                run_mode=mode,
                max_steps=max_steps,
                out_dir=self.out_dir,
                confirm=None,
                stop_requested=self._stop_flag.is_set,
            )
            payload = {
                "status": result.status,
                "summary": result.summary,
                "steps": result.steps,
                "run_dir": str(result.run_dir),
                "report": str(result.report_path) if result.report_path else None,
            }
            self._last = payload
            return _text(json.dumps(payload, ensure_ascii=False))
        except LowgearError as exc:
            return _text(str(exc), error=True)
        except Exception as exc:
            return _text(f"Run failed: {exc}", error=True)
        finally:
            self._running = False
            self._lock.release()

    def _tool_stop(self, _args: dict) -> dict:
        if not self._running:
            return _text("No run is active.")
        self._stop_flag.set()
        return _text("Stop requested; the run will stop before its next action.")

    def call_tool(self, name: str, args: dict | None) -> dict:
        arguments = args if isinstance(args, dict) else {}
        handlers = {
            "lowgear_status": self._tool_status,
            "lowgear_list_modes": self._tool_modes,
            "lowgear_observe": self._tool_observe,
            "lowgear_run_task": self._tool_run,
            "lowgear_stop": self._tool_stop,
        }
        handler = handlers.get(name)
        if handler is None:
            return _text(f"Unknown tool {name!r}.", error=True)
        return handler(arguments)

    # ---------- JSON-RPC ----------

    def handle(self, message: dict) -> dict | None:
        if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
            return {"jsonrpc": "2.0", "id": message.get("id") if isinstance(message, dict) else None, "error": {"code": -32600, "message": "Invalid Request"}}
        method = message.get("method")
        request_id = message.get("id")
        is_notification = "id" not in message
        if method == "initialize":
            params = message.get("params") or {}
            result = {
                "protocolVersion": params.get("protocolVersion") or PROTOCOL_VERSION,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "lowgear", "version": __version__},
            }
        elif method == "notifications/initialized":
            return None
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": TOOLS}
        elif method == "tools/call":
            params = message.get("params") or {}
            result = self.call_tool(str(params.get("name") or ""), params.get("arguments"))
        else:
            if is_notification:
                return None
            return {"jsonrpc": "2.0", "id": request_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}
        if is_notification:
            return None
        return {"jsonrpc": "2.0", "id": request_id, "result": result}

    def serve_stdio(self, in_stream=None, out_stream=None) -> int:
        source = in_stream or sys.stdin
        sink = out_stream or sys.stdout
        for line in source:
            line = line.strip()
            if not line:
                continue
            try:
                message = json.loads(line)
            except json.JSONDecodeError:
                response = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
            else:
                response = self.handle(message)
            if response is not None:
                sink.write(json.dumps(response, ensure_ascii=False) + "\n")
                sink.flush()
        return 0

    def serve_http(self, host: str = "127.0.0.1", port: int = 8766, token: str = "") -> int:
        if host not in {"127.0.0.1", "localhost", "::1"}:
            raise LowgearError("MCP HTTP only binds to a loopback address.")
        if not token:
            raise LowgearError("Set LOWGEAR_MCP_TOKEN to a non-empty bearer token before starting HTTP MCP.")
        server = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                if self.path.split("?")[0] != "/mcp":
                    self.send_error(404)
                    return
                if self.headers.get("Authorization") != f"Bearer {token}":
                    self.send_error(401, "Unauthorized")
                    return
                length = int(self.headers.get("Content-Length") or 0)
                try:
                    message = json.loads(self.rfile.read(length).decode("utf-8"))
                    response = server.handle(message)
                except Exception as exc:
                    response = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}}
                if response is None:
                    self.send_response(202)
                    self.end_headers()
                    return
                data = json.dumps(response, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        httpd = ThreadingHTTPServer((host, port), Handler)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            httpd.server_close()
        return 0
