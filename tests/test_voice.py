import io
import json
import urllib.error

import pytest

from lowgear.errors import VoiceError
from lowgear.voice import capture_voice_goal, transcribe_wav

WAV = b"RIFF\x24\x00\x00\x00WAVEfmt " + b"\x00" * 32


def test_transcribe_sends_multipart_and_returns_text(monkeypatch):
    calls = []

    def transport(request, timeout):
        calls.append(request)
        return json.dumps({"text": "  Open   Notepad \n"}).encode("utf-8")

    monkeypatch.setenv("LOWGEAR_BASE_URL", "http://localhost:9000/v1")
    text = transcribe_wav(WAV, model="whisper-1", api_key="sk-secret", transport=transport)
    assert text == "Open Notepad"
    request = calls[0]
    assert request.full_url == "http://localhost:9000/v1/audio/transcriptions"
    assert request.get_header("Authorization") == "Bearer sk-secret"
    content_type = request.get_header("Content-type")
    assert content_type.startswith("multipart/form-data; boundary=")
    boundary = content_type.split("boundary=", 1)[1].encode()
    body = request.data
    assert b'name="model"\r\n\r\nwhisper-1' in body
    assert b'name="file"; filename="goal.wav"' in body
    assert b"Content-Type: audio/wav" in body
    assert WAV in body
    assert body.endswith(b"--" + boundary + b"--\r\n")


def test_http_error_is_clear_and_redacts_key():
    def transport(request, timeout):
        raise urllib.error.HTTPError(
            request.full_url,
            401,
            "Unauthorized",
            hdrs=None,
            fp=io.BytesIO(b'{"error":"bad key sk-very-secret"}'),
        )

    with pytest.raises(VoiceError) as caught:
        transcribe_wav(WAV, model="whisper-1", base_url="http://localhost:9/v1", api_key="sk-very-secret", transport=transport)
    message = str(caught.value)
    assert "HTTP 401" in message
    assert "LOWGEAR_API_KEY" in message
    assert "sk-very-secret" not in message


def test_voice_errors_for_empty_text_and_bad_payloads():
    for raw in (b"not json", b"[]", b"{}", b'{"text": "   "}', b'{"error": {"message": "nope"}}'):
        with pytest.raises(VoiceError):
            transcribe_wav(
                WAV,
                model="whisper-1",
                base_url="http://localhost:1234/v1",
                api_key="",
                transport=lambda request, timeout, raw=raw: raw,
            )
    with pytest.raises(VoiceError, match="empty"):
        transcribe_wav(b"", model="m", base_url="http://localhost:1/v1", api_key="")


def test_capture_voice_goal_uses_recorder_and_env_model(monkeypatch):
    seen = {}

    def recorder(seconds):
        seen["seconds"] = seconds
        return WAV

    def transport(request, timeout):
        seen["body"] = request.data
        return json.dumps({"text": "Close the calculator"}).encode("utf-8")

    monkeypatch.setenv("LOWGEAR_STT_MODEL", "local-whisper")
    monkeypatch.delenv("LOWGEAR_BASE_URL", raising=False)
    monkeypatch.delenv("LOWGEAR_API_KEY", raising=False)
    text = capture_voice_goal(3.0, base_url="http://localhost:1234/v1", api_key="", transport=transport, recorder=recorder)
    assert text == "Close the calculator"
    assert seen["seconds"] == 3.0
    assert b"local-whisper" in seen["body"]
    with pytest.raises(VoiceError):
        capture_voice_goal(0.2, recorder=recorder)
    with pytest.raises(VoiceError):
        capture_voice_goal(30.0, recorder=recorder)
