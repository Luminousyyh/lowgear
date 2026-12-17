"""Credentials and account backends.

API keys come from environment variables or the OS credential store (keyring).
Codex / ChatGPT account access is delegated to the official ``codex`` CLI; this
module never reads or copies ``auth.json`` tokens.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass

from .errors import LowgearError

SERVICE = "lowgear"
PROVIDER_ENV = {
    "openai": ("OPENAI_API_KEY", "LOWGEAR_API_KEY"),
    "deepseek": ("DEEPSEEK_API_KEY", "LOWGEAR_API_KEY"),
    "openrouter": ("OPENROUTER_API_KEY", "LOWGEAR_API_KEY"),
    "openai-compatible": ("LOWGEAR_API_KEY",),
    "openai-realtime": ("OPENAI_API_KEY", "LOWGEAR_API_KEY", "LOWGEAR_REALTIME_API_KEY"),
    "chatgpt": (),
}


class AuthError(LowgearError):
    pass


@dataclass(frozen=True)
class KeyInfo:
    provider: str
    configured: bool
    source: str  # env:NAME | keyring | none


def _keyring():
    try:
        import keyring

        return keyring
    except Exception:
        return None


def env_key(provider: str) -> tuple[str | None, str | None]:
    for name in PROVIDER_ENV.get(provider, ("LOWGEAR_API_KEY",)):
        value = os.environ.get(name)
        if value and value.strip():
            return value.strip(), f"env:{name}"
    return None, None


def keyring_key(provider: str) -> str | None:
    store = _keyring()
    if store is None:
        return None
    try:
        value = store.get_password(SERVICE, provider)
    except Exception:
        return None
    return value.strip() if value and value.strip() else None


def resolve_key(provider: str) -> tuple[str | None, str | None]:
    value, source = env_key(provider)
    if value:
        return value, source
    value = keyring_key(provider)
    if value:
        return value, "keyring"
    return None, None


def key_status(provider: str) -> KeyInfo:
    _, source = resolve_key(provider)
    return KeyInfo(provider=provider, configured=bool(source), source=source or "none")


def set_key(provider: str, key: str) -> None:
    store = _keyring()
    if store is None:
        raise AuthError(
            'System credential storage is unavailable. Install `keyring` (python -m pip install "keyring>=24") '
            "or export the provider's API key environment variable instead."
        )
    key = key.strip()
    if not key:
        raise AuthError("The key is empty.")
    try:
        store.set_password(SERVICE, provider, key)
    except Exception as exc:
        raise AuthError(f"Could not save the key in the system credential store: {exc}") from exc


def clear_key(provider: str) -> bool:
    store = _keyring()
    if store is None:
        return False
    try:
        store.delete_password(SERVICE, provider)
        return True
    except Exception:
        return False


# ---------- Codex / ChatGPT account ----------

def find_codex() -> str | None:
    return shutil.which("codex")


@dataclass(frozen=True)
class CodexStatus:
    installed: bool
    logged_in: bool
    detail: str


def codex_status(codex: str | None = None) -> CodexStatus:
    path = codex or find_codex()
    if not path:
        return CodexStatus(False, False, "codex CLI not found on PATH")
    try:
        proc = subprocess.run(
            [path, "login", "status"],
            capture_output=True,
            text=True,
            timeout=15,
            encoding="utf-8",
            errors="replace",
        )
    except Exception as exc:
        return CodexStatus(True, False, f"could not run `codex login status`: {exc}")
    output = " ".join((proc.stdout + " " + proc.stderr).split())
    lowered = output.lower()
    logged_in = proc.returncode == 0 and "not logged in" not in lowered and "logged out" not in lowered
    return CodexStatus(True, logged_in, output[:240] or ("logged in" if logged_in else "not logged in"))


def codex_login(device: bool = False, codex: str | None = None) -> int:
    path = codex or find_codex()
    if not path:
        raise AuthError("codex CLI not found on PATH. Install Codex CLI first, then run `lowgear auth login codex`.")
    command = [path, "login"] + (["--device-auth"] if device else [])
    try:
        return int(subprocess.call(command))
    except Exception as exc:
        raise AuthError(f"Could not start `codex login`: {exc}") from exc
