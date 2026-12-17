"""Non-secret configuration loaded from a small TOML file.

Secrets are never read from this file; use environment variables or the OS
credential store (`lowgear auth set-key`). Precedence is CLI > env > file > defaults.
"""

from __future__ import annotations

import os
import sys
import tomllib
from pathlib import Path
from typing import Any


def config_path() -> Path:
    if sys.platform.startswith("win"):
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
        return base / "lowgear" / "config.toml"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "lowgear" / "config.toml"
    base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "lowgear" / "config.toml"


def load_config(path: str | Path | None = None) -> dict[str, Any]:
    file = Path(path) if path else config_path()
    if not file.is_file():
        return {}
    try:
        with file.open("rb") as handle:
            data = tomllib.load(handle)
    except (OSError, tomllib.TOMLDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def setting(section: str, key: str, default: Any = None) -> Any:
    data = load_config()
    table = data.get(section)
    if isinstance(table, dict) and key in table:
        return table[key]
    return data.get(f"{section}_{key}", default)
