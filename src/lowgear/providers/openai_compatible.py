"""Vision planning through any OpenAI-compatible ``/chat/completions`` server."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable

from ..actions import Action, parse_action
from ..errors import ActionError, ProviderError
from ..observe import Observation
from ..prompt import SYSTEM_PROMPT, build_user_text, image_data_url
from .base import Provider

DEFAULT_BASE_URL = "https://api.openai.com/v1"
DEFAULT_TIMEOUT = 120.0

HttpTransport = Callable[[urllib.request.Request, float], bytes]


def _default_transport(request: urllib.request.Request, timeout: float) -> bytes:
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def _redact_secret(text: str, secret: str | None) -> str:
    """Never let a server echo an API key back into an error message."""
    if secret:
        text = text.replace(secret, "[redacted]")
    return text


def _content_to_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, dict) and isinstance(part.get("text"), str):
                parts.append(part["text"])
            elif isinstance(part, str):
                parts.append(part)
        return "\n".join(parts)
    return ""


class OpenAICompatibleProvider(Provider):
    """Works with OpenAI, OpenRouter, Ollama, LM Studio, vLLM, and similar APIs."""

    def __init__(
        self,
        *,
        model: str,
        base_url: str = DEFAULT_BASE_URL,
        api_key: str | None = None,
        timeout: float = DEFAULT_TIMEOUT,
        transport: HttpTransport | None = None,
    ) -> None:
        if not model or not model.strip():
            raise ProviderError("A model name is required.")
        if not base_url or not base_url.strip():
            raise ProviderError("A base URL is required.")
        self.model = model.strip()
        self.base_url = base_url.strip().rstrip("/")
        self._api_key = api_key.strip() if api_key else None
        self.timeout = timeout
        self._transport = transport or _default_transport
        self.name = "openai-compatible"

    def __repr__(self) -> str:  # never expose the key
        return f"OpenAICompatibleProvider(model={self.model!r}, base_url={self.base_url!r})"

    @property
    def endpoint(self) -> str:
        return f"{self.base_url}/chat/completions"

    @classmethod
    def from_env(
        cls,
        *,
        model: str | None = None,
        base_url: str | None = None,
        transport: HttpTransport | None = None,
    ) -> "OpenAICompatibleProvider":
        resolved_model = (model or os.environ.get("LOWGEAR_MODEL") or "").strip()
        resolved_base = (base_url or os.environ.get("LOWGEAR_BASE_URL") or DEFAULT_BASE_URL).strip()
        api_key = os.environ.get("LOWGEAR_API_KEY") or None
        if not resolved_model:
            raise ProviderError(
                "No model configured. Set LOWGEAR_MODEL (for example gpt-4.1-mini) "
                "or pass --model. See docs/providers.md for local-model examples."
            )
        host = urllib.parse.urlparse(resolved_base).hostname or ""
        if not api_key and host.endswith("openai.com"):
            raise ProviderError(
                "LOWGEAR_API_KEY is not set. Export it in your shell; keys are read "
                "only from the environment, never from command-line flags."
            )
        return cls(
            model=resolved_model,
            base_url=resolved_base,
            api_key=api_key,
            transport=transport,
        )

    def _messages(self, obs: Observation) -> list[dict[str, Any]]:
        return [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": build_user_text(obs)},
                    {"type": "image_url", "image_url": {"url": image_data_url(obs.jpeg)}},
                ],
            },
        ]

    def _complete(self, messages: list[dict[str, Any]]) -> str:
        payload = {"model": self.model, "messages": messages}
        data = json.dumps(payload).encode("utf-8")
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        request = urllib.request.Request(self.endpoint, data=data, headers=headers, method="POST")
        try:
            raw = self._transport(request, self.timeout)
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read(400).decode("utf-8", errors="replace")
            except Exception:
                pass
            detail = " ".join(_redact_secret(detail, self._api_key).split())[:300]
            suffix = f" Response: {detail}" if detail else ""
            hint = ""
            if exc.code in {401, 403}:
                hint = " Check LOWGEAR_API_KEY and that the model is enabled for this key."
            elif exc.code == 404:
                hint = " Check LOWGEAR_BASE_URL (it usually ends in /v1) and the model name."
            raise ProviderError(
                f"Model request failed with HTTP {exc.code}.{hint}{suffix}".rstrip()
            ) from exc
        except urllib.error.URLError as exc:
            reason = _redact_secret(str(exc.reason), self._api_key)
            raise ProviderError(f"Could not reach the model endpoint: {reason}") from exc
        except TimeoutError as exc:
            raise ProviderError(f"Model request timed out after {self.timeout:g}s.") from exc
        except OSError as exc:
            raise ProviderError(
                f"Model request failed: {_redact_secret(str(exc), self._api_key)}"
            ) from exc

        try:
            response = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ProviderError("The model endpoint returned a non-JSON response.") from exc
        if not isinstance(response, dict):
            raise ProviderError("The model endpoint returned an unexpected response shape.")
        if "error" in response and not response.get("choices"):
            error = response["error"]
            message = error.get("message") if isinstance(error, dict) else str(error)
            message = _redact_secret(str(message), self._api_key)[:300]
            raise ProviderError(f"The model endpoint reported an error: {message}")
        try:
            content = _content_to_text(response["choices"][0]["message"].get("content"))
        except (AttributeError, KeyError, IndexError, TypeError) as exc:
            raise ProviderError("The model response did not contain a message.") from exc
        if not content.strip():
            raise ProviderError("The model returned an empty message.")
        return content

    def plan(self, observation: Observation) -> Action:
        messages = self._messages(observation)
        first_content = self._complete(messages)
        try:
            return parse_action(first_content, image_size=observation.image_size)
        except ActionError as first_error:
            messages = messages + [
                {"role": "assistant", "content": first_content},
                {
                    "role": "user",
                    "content": (
                        f"That reply was not a valid Lowgear action: {first_error} "
                        "Return exactly one valid JSON action object and nothing else."
                    ),
                },
            ]
            second_content = self._complete(messages)
            try:
                return parse_action(second_content, image_size=observation.image_size)
            except ActionError as second_error:
                raise ProviderError(
                    f"The model did not return a valid action after one correction: {second_error}"
                ) from second_error
