"""One place to resolve a provider string, endpoint, model, and credential."""

from __future__ import annotations

import os
import urllib.parse
from dataclasses import dataclass

from .. import auth
from ..config import load_config
from ..errors import ProviderError
from .codex_cli import CodexCliProvider
from .openai_compatible import DEFAULT_BASE_URL, OpenAICompatibleProvider


@dataclass(frozen=True)
class ProviderSpec:
    vendor: str
    base_url: str
    default_model: str
    capabilities: tuple[str, ...] = ()


SPECS: dict[str, ProviderSpec] = {
    "openai": ProviderSpec("openai", DEFAULT_BASE_URL, "", ("vision", "audio", "realtime")),
    "deepseek": ProviderSpec("deepseek", "https://api.deepseek.com/v1", "deepseek-flash", ("chat",)),
    "openrouter": ProviderSpec("openrouter", "https://openrouter.ai/api/v1", "", ("vision",)),
    "ollama": ProviderSpec("ollama", "http://localhost:11434/v1", "", ("vision", "local")),
    "lmstudio": ProviderSpec("lmstudio", "http://localhost:1234/v1", "", ("vision", "local")),
    "vllm": ProviderSpec("vllm", "http://localhost:8000/v1", "", ("vision", "local")),
    "openai-compatible": ProviderSpec("openai-compatible", DEFAULT_BASE_URL, "", ("vision",)),
    "chatgpt": ProviderSpec("chatgpt", "", "", ("vision", "account")),
    "openai-realtime": ProviderSpec("openai-realtime", "https://api.openai.com/v1", "gpt-realtime", ("realtime", "audio")),
}

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "0.0.0.0"}


def parse_spec(spec: str | None) -> tuple[str, str]:
    """Split ``vendor:model`` into its parts."""
    if not spec:
        return "", ""
    if ":" not in spec:
        return "", spec.strip()
    vendor, model = spec.split(":", 1)
    vendor = vendor.strip().lower()
    if vendor not in SPECS:
        raise ProviderError(
            f"Unknown provider {vendor!r}. Known providers: {', '.join(sorted(SPECS))}."
        )
    return vendor, model.strip()


def _is_local(base_url: str) -> bool:
    host = (urllib.parse.urlparse(base_url).hostname or "").lower()
    return host in LOCAL_HOSTS


def resolve(
    spec: str | None = None,
    *,
    model: str | None = None,
    base_url: str | None = None,
) -> dict:
    config = load_config()
    spec_vendor, spec_model = parse_spec(spec)
    if spec is None:
        spec_vendor = (os.environ.get("LOWGEAR_PROVIDER") or config.get("provider") or "").strip().lower()
        if spec_vendor and spec_vendor not in SPECS:
            raise ProviderError(f"Unknown provider {spec_vendor!r} in configuration.")
    vendor = spec_vendor or "openai-compatible"
    info = SPECS[vendor]

    def pick(*values: str | None) -> str:
        for value in values:
            if value and str(value).strip():
                return str(value).strip()
        return ""

    if vendor == "chatgpt":
        chosen_model = pick(model, spec_model, info.default_model)
        return {"vendor": vendor, "model": chosen_model, "base_url": "", "api_key": None, "spec": info}

    base_urls = config.get("base_urls") if isinstance(config.get("base_urls"), dict) else {}
    chosen_base = pick(
        base_url,
        os.environ.get("LOWGEAR_BASE_URL"),
        base_urls.get(vendor),
        info.base_url,
        DEFAULT_BASE_URL,
    )
    chosen_model = pick(
        model,
        spec_model,
        os.environ.get("LOWGEAR_MODEL"),
        config.get("model"),
        info.default_model,
    )
    if not chosen_model:
        raise ProviderError(
            f"No model for provider {vendor!r}. Use `{vendor}:<model>` or set LOWGEAR_MODEL."
        )
    api_key, key_source = auth.resolve_key(vendor)
    if not api_key and not _is_local(chosen_base) and vendor != "openai-compatible" and vendor != "openai-realtime":
        names = " or ".join(auth.PROVIDER_ENV.get(vendor, ("LOWGEAR_API_KEY",)))
        raise ProviderError(
            f"No API key for {vendor!r}. Set {names}, or run `lowgear auth set-key {vendor}`."
        )
    return {
        "vendor": vendor,
        "model": chosen_model,
        "base_url": chosen_base,
        "api_key": api_key,
        "key_source": key_source or "none",
        "spec": info,
    }


def build_provider(
    spec: str | None = None,
    *,
    model: str | None = None,
    base_url: str | None = None,
    **kwargs,
):
    resolved = resolve(spec, model=model, base_url=base_url)
    vendor = resolved["vendor"]
    if vendor == "chatgpt":
        return CodexCliProvider(model=resolved["model"], **kwargs)
    if vendor == "openai-realtime":
        raise ProviderError("openai-realtime is a live-voice provider; start it with `lowgear live --engine realtime`.")
    provider = OpenAICompatibleProvider(
        model=resolved["model"],
        base_url=resolved["base_url"],
        api_key=resolved["api_key"],
        **kwargs,
    )
    provider.name = vendor
    return provider


def status_rows() -> list[dict]:
    config = load_config()
    rows = []
    for vendor, info in SPECS.items():
        if vendor == "chatgpt":
            codex = auth.codex_status()
            rows.append(
                {
                    "vendor": vendor,
                    "base_url": "codex CLI",
                    "model": "(signed-in account)",
                    "key": "logged in" if codex.logged_in else ("installed, not logged in" if codex.installed else "codex not found"),
                    "capabilities": ", ".join(info.capabilities),
                }
            )
            continue
        base = (config.get("base_urls") or {}).get(vendor, info.base_url) if isinstance(config.get("base_urls"), dict) else info.base_url
        key = auth.key_status(vendor)
        rows.append(
            {
                "vendor": vendor,
                "base_url": base,
                "model": info.default_model or "(set in provider string)",
                "key": f"set ({key.source})" if key.configured else ("not needed (local)" if _is_local(base) else "not set"),
                "capabilities": ", ".join(info.capabilities) or "chat, vision",
            }
        )
    return rows
