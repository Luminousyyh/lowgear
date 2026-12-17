"""Use a signed-in Codex CLI as a vision planner (no API key, no token copying)."""

from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path

from ..actions import Action, parse_action
from ..auth import find_codex
from ..errors import ActionError, ProviderError
from ..observe import Observation
from ..prompt import SYSTEM_PROMPT, build_user_text
from .base import Provider


class CodexCliProvider(Provider):
    name = "codex"

    def __init__(self, model: str = "", codex: str | None = None, timeout: float = 180.0) -> None:
        self.model = model or "codex-account"
        self._codex = codex
        self.timeout = timeout

    def __repr__(self) -> str:
        return f"CodexCliProvider(model={self.model!r})"

    def _command(self, codex: str, image_path: Path | None, prompt: str) -> list[str]:
        command = [
            codex,
            "exec",
            "--json",
            "--sandbox",
            "read-only",
            "--skip-git-repo-check",
        ]
        if image_path is not None:
            command += ["--image", str(image_path)]
        return command

    def _extract_text(self, raw: str) -> str:
        """Collect agent text from `codex exec --json` JSONL, falling back to plain output."""
        messages: list[str] = []
        plain: list[str] = []
        for line in raw.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                plain.append(line)
                continue
            if not isinstance(event, dict):
                continue
            item = event.get("item") if isinstance(event.get("item"), dict) else {}
            candidates = [
                item.get("text"),
                event.get("text"),
                event.get("message"),
                event.get("result"),
            ]
            for value in candidates:
                if isinstance(value, str) and "{" in value:
                    messages.append(value)
            if event.get("type") in {"agent_message", "message"} and isinstance(event.get("content"), str):
                messages.append(event["content"])
        if messages:
            return messages[-1]
        return "\n".join(plain)

    def plan(self, observation: Observation) -> Action:
        codex = self._codex or find_codex()
        if not codex:
            raise ProviderError(
                "No Codex CLI found on PATH. Install Codex CLI and run `lowgear auth login codex`, "
                "or configure an API provider instead."
            )
        prompt = (
            SYSTEM_PROMPT
            + "\n\nYou are being run through `codex exec` in read-only mode. Do not use tools or "
            "shell commands. Return only the one JSON action object.\n\n"
            + build_user_text(observation)
        )
        with tempfile.TemporaryDirectory(prefix="lowgear-codex-") as tmp:
            image_path = None
            if observation.jpeg:
                image_path = Path(tmp) / "frame.jpg"
                image_path.write_bytes(observation.jpeg)
            try:
                proc = subprocess.run(
                    self._command(codex, image_path, prompt),
                    input=prompt,
                    capture_output=True,
                    text=True,
                    timeout=self.timeout,
                    cwd=tmp,
                    encoding="utf-8",
                    errors="replace",
                )
            except subprocess.TimeoutExpired as exc:
                raise ProviderError(f"Codex CLI timed out after {self.timeout:g}s.") from exc
            except OSError as exc:
                raise ProviderError(f"Could not start Codex CLI: {exc}") from exc
        if proc.returncode != 0:
            detail = " ".join((proc.stderr or proc.stdout).split())[:300]
            raise ProviderError(f"Codex CLI exited with status {proc.returncode}: {detail}")
        text = self._extract_text(proc.stdout)
        if not text.strip():
            raise ProviderError("Codex CLI returned no agent message.")
        try:
            return parse_action(text, image_size=observation.image_size if observation.image else None)
        except ActionError as exc:
            raise ProviderError(f"Codex CLI did not return a valid action: {exc}") from exc
