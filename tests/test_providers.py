import io
import json
import urllib.error

import pytest

from lowgear.actions import Action
from lowgear.errors import ProviderError
from lowgear.observe import build_observation
from lowgear.providers.openai_compatible import OpenAICompatibleProvider
from tests.fakes import FakeBackend


def make_observation():
    return build_observation(FakeBackend(), "Open the settings window", 1, 5, [])


def chat_response(content):
    return json.dumps(
        {
            "id": "chatcmpl-test",
            "choices": [{"index": 0, "message": {"role": "assistant", "content": content}}],
        }
    ).encode("utf-8")


def test_plan_sends_system_image_and_returns_action():
    calls = []

    def transport(request, timeout):
        calls.append((request, timeout))
        return chat_response('```json\n{"action":"click","x":100,"y":200,"reason":"settings"}\n```')

    provider = OpenAICompatibleProvider(
        model="vision-1",
        base_url="https://api.example.test/v1/",
        api_key="sk-test-secret",
        transport=transport,
    )
    obs = make_observation()
    action = provider.plan(obs)
    assert action == Action("click", {"x": 100, "y": 200}, "settings")
    assert len(calls) == 1
    request, timeout = calls[0]
    assert request.full_url == "https://api.example.test/v1/chat/completions"
    assert timeout == provider.timeout
    assert request.get_header("Authorization") == "Bearer sk-test-secret"
    body = json.loads(request.data.decode("utf-8"))
    assert body["model"] == "vision-1"
    assert body["messages"][0]["role"] == "system"
    user_content = body["messages"][1]["content"]
    assert user_content[0]["type"] == "text"
    assert "Open the settings window" in user_content[0]["text"]
    assert user_content[1]["image_url"]["url"].startswith("data:image/jpeg;base64,")
    assert "sk-test-secret" not in repr(provider)


def test_invalid_first_reply_is_retried_once_with_correction():
    bodies = []
    replies = iter(["I would click the button.", '{"action":"wait","seconds":1}'])

    def transport(request, timeout):
        bodies.append(json.loads(request.data.decode("utf-8")))
        return chat_response(next(replies))

    provider = OpenAICompatibleProvider(model="m", base_url="http://localhost:1234/v1", transport=transport)
    action = provider.plan(make_observation())
    assert action.kind == "wait"
    assert len(bodies) == 2
    correction = bodies[1]["messages"]
    assert correction[-2]["role"] == "assistant"
    assert correction[-1]["role"] == "user"
    assert "not a valid Lowgear action" in correction[-1]["content"]


def test_two_invalid_replies_raise_provider_error():
    provider = OpenAICompatibleProvider(
        model="m",
        base_url="http://localhost:1234/v1",
        transport=lambda request, timeout: chat_response("still not json"),
    )
    with pytest.raises(ProviderError, match="after one correction"):
        provider.plan(make_observation())


def test_content_parts_are_joined_and_empty_content_is_an_error():
    content = [
        {"type": "text", "text": '{"action":"finish",'},
        {"type": "text", "text": '"summary":"done"}'},
    ]
    provider = OpenAICompatibleProvider(
        model="m",
        base_url="http://localhost:1234/v1",
        transport=lambda request, timeout: chat_response(content),
    )
    assert provider.plan(make_observation()).args["summary"] == "done"

    empty = OpenAICompatibleProvider(
        model="m",
        base_url="http://localhost:1234/v1",
        transport=lambda request, timeout: chat_response(""),
    )
    with pytest.raises(ProviderError, match="empty message"):
        empty.plan(make_observation())


def test_http_errors_are_clear_and_never_include_the_key():
    def transport(request, timeout):
        raise urllib.error.HTTPError(
            request.full_url,
            401,
            "Unauthorized",
            hdrs=None,
            fp=io.BytesIO(b'{"error":{"message":"invalid api key sk-test-secret"}}'),
        )

    provider = OpenAICompatibleProvider(
        model="m",
        base_url="https://api.example.test/v1",
        api_key="sk-test-secret",
        transport=transport,
    )
    with pytest.raises(ProviderError) as caught:
        provider.plan(make_observation())
    message = str(caught.value)
    assert "HTTP 401" in message
    assert "LOWGEAR_API_KEY" in message
    assert "sk-test-secret" not in message


def test_network_errors_and_bad_payloads_are_provider_errors():
    def offline(request, timeout):
        raise urllib.error.URLError("connection refused")

    provider = OpenAICompatibleProvider(model="m", base_url="http://localhost:9/v1", transport=offline)
    with pytest.raises(ProviderError, match="Could not reach"):
        provider.plan(make_observation())

    for raw in (b"not json", b"[]", b'{"choices": []}', b'{"error": {"message": "nope"}}'):
        bad = OpenAICompatibleProvider(
            model="m", base_url="http://localhost:1234/v1", transport=lambda r, t, raw=raw: raw
        )
        with pytest.raises(ProviderError):
            bad.plan(make_observation())


def test_from_env_configuration(monkeypatch):
    for name in ("LOWGEAR_MODEL", "LOWGEAR_BASE_URL", "LOWGEAR_API_KEY"):
        monkeypatch.delenv(name, raising=False)

    with pytest.raises(ProviderError, match="LOWGEAR_MODEL"):
        OpenAICompatibleProvider.from_env()

    monkeypatch.setenv("LOWGEAR_MODEL", "gpt-vision")
    with pytest.raises(ProviderError, match="LOWGEAR_API_KEY"):
        OpenAICompatibleProvider.from_env()

    monkeypatch.setenv("LOWGEAR_BASE_URL", "http://localhost:11434/v1")
    local = OpenAICompatibleProvider.from_env()
    assert local.model == "gpt-vision"
    assert local.base_url == "http://localhost:11434/v1"
    assert local._api_key is None

    monkeypatch.setenv("LOWGEAR_API_KEY", "sk-env-secret")
    monkeypatch.setenv("LOWGEAR_BASE_URL", "https://api.example.test/v1")
    configured = OpenAICompatibleProvider.from_env(model="override", base_url="http://127.0.0.1:8000/v1")
    assert configured.model == "override"
    assert configured.base_url == "http://127.0.0.1:8000/v1"
    assert "sk-env-secret" not in repr(configured)
