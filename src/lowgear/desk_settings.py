"""Session-only model settings for the desktop window."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

from .backends.simulated import SimulatedBackend
from .demo import DEMO_GOAL
from .errors import ProviderError
from .observe import build_observation
from .providers.openai_compatible import OpenAICompatibleProvider


def desk_runs() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        return base / "Lowgear" / "runs"
    return Path.home() / "Lowgear" / "runs"


def session_provider(model: str, base_url: str, key: str) -> OpenAICompatibleProvider:
    """Use only the entered key. Never forward a key from another endpoint."""
    model, base_url, key = model.strip(), base_url.strip().rstrip("/"), key.strip()
    if not model:
        raise ProviderError("Enter the ID of a vision model available on this server.")
    try:
        url = urlsplit(base_url)
        host = url.hostname
        _ = url.port
    except ValueError as exc:
        raise ProviderError("Check the server address and port.") from exc
    if (not host or url.username is not None or url.password is not None or url.query or
            url.fragment or "\\" in base_url or any(c.isspace() for c in base_url)):
        raise ProviderError("Enter a base URL without credentials, spaces or query parameters.")
    if url.scheme != "https" and not (url.scheme == "http" and host in {"localhost", "127.0.0.1", "::1"}):
        raise ProviderError("Use HTTPS for a remote server or HTTP on localhost.")
    if url.path.endswith("/chat/completions"):
        raise ProviderError("Remove /chat/completions from the base URL. Lowgear adds it.")
    if host in {"api.openai.com", "openrouter.ai"} and not key:
        raise ProviderError("This server requires an API key.")
    if key and (not key.isascii() or not key.isprintable() or any(c.isspace() for c in key)):
        raise ProviderError("The key contains spaces or non-ASCII characters. Check the copied text.")
    return OpenAICompatibleProvider(model=model, base_url=base_url, api_key=key or None)


def test_planner(provider: OpenAICompatibleProvider) -> None:
    """Exercise image input and action parsing with a generated desktop only."""
    sample = build_observation(SimulatedBackend(), DEMO_GOAL, 1, 1, [])
    if getattr(provider, "text_only", False):
        from dataclasses import replace
        sample = replace(sample,view="Window 1\ne1 Edit 'Note'",goal="Write hello in the note.")
    provider.plan(sample)  # Never execute the proposed action.
