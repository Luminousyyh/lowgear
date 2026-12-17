"""Read-mostly environment checks. Doctor never sends mouse or keyboard input."""

from __future__ import annotations

import os
import platform
import sys
import tempfile
import urllib.parse
from dataclasses import dataclass
from pathlib import Path

from .providers.openai_compatible import DEFAULT_BASE_URL


@dataclass(frozen=True)
class Check:
    name: str
    status: str  # ok | warn | fail
    detail: str


def run_checks() -> list[Check]:
    checks: list[Check] = []

    version = sys.version_info
    py_ok = version >= (3, 11)
    checks.append(
        Check(
            "Python",
            "ok" if py_ok else "fail",
            f"{version.major}.{version.minor}.{version.micro}" + ("" if py_ok else " (3.11+ required)"),
        )
    )

    system = platform.system() or "unknown"
    if system == "Windows":
        checks.append(Check("Platform", "ok", f"Windows {platform.release()} (primary v0.1 target)"))
    else:
        checks.append(
            Check(
                "Platform",
                "warn",
                f"{system} · same libraries are used, but v0.1 is only validated on Windows 10/11",
            )
        )

    try:
        import PIL

        checks.append(Check("Pillow", "ok", getattr(PIL, "__version__", "installed")))
    except Exception as exc:
        checks.append(Check("Pillow", "fail", f"not importable: {exc}"))

    checks.append(_check_module("PyAutoGUI", "pyautogui"))
    checks.append(_check_module("pyperclip", "pyperclip"))

    try:
        from .backends import load_desktop_backend

        capture = load_desktop_backend().capture()
        width, height = capture.screen_size
        checks.append(Check("Screen capture", "ok", f"{width} x {height} px from the primary display"))
    except Exception as exc:
        checks.append(Check("Screen capture", "fail", str(exc)))

    model = (os.environ.get("LOWGEAR_MODEL") or "").strip()
    base_url = (os.environ.get("LOWGEAR_BASE_URL") or DEFAULT_BASE_URL).strip()
    api_key = (os.environ.get("LOWGEAR_API_KEY") or "").strip()
    host = urllib.parse.urlparse(base_url).hostname or ""
    local_host = host in {"localhost", "127.0.0.1", "::1", "0.0.0.0"}

    if model:
        checks.append(Check("Model", "ok", f"LOWGEAR_MODEL={model}"))
    else:
        checks.append(Check("Model", "warn", "LOWGEAR_MODEL is not set (needed for `run`, not for `demo`)"))

    endpoint_status = "ok"
    endpoint_detail = base_url
    if api_key:
        endpoint_detail += " · LOWGEAR_API_KEY is set (hidden)"
    elif local_host:
        endpoint_detail += " · local endpoint, no key needed"
    else:
        endpoint_status = "warn"
        endpoint_detail += " · LOWGEAR_API_KEY is not set (needed for `run`; `demo` works offline)"
    checks.append(Check("Endpoint", endpoint_status, endpoint_detail))

    try:
        cwd = Path.cwd()
        with tempfile.TemporaryDirectory(prefix=".lowgear-write-test-", dir=cwd):
            pass
        checks.append(Check("Run directory", "ok", f"{cwd} is writable"))
    except Exception as exc:
        checks.append(Check("Run directory", "fail", f"current directory is not writable: {exc}"))

    return checks


def _check_module(label: str, module: str) -> Check:
    try:
        imported = __import__(module)
        version = getattr(imported, "__version__", "")
        detail = version if version else "importable"
        return Check(label, "ok", detail)
    except Exception as exc:
        return Check(label, "fail", f"not importable: {exc}")


def format_checks(checks: list[Check]) -> str:
    marks = {"ok": " OK ", "warn": "WARN", "fail": "FAIL"}
    lines = []
    for check in checks:
        lines.append(f"[{marks.get(check.status, '????')}] {check.name:<15} {check.detail}")
    return "\n".join(lines)


def checks_passed(checks: list[Check]) -> bool:
    return not any(check.status == "fail" for check in checks)
