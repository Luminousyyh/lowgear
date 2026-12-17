"""Optional voice goals: record a short WAV and ask an OpenAI-compatible STT endpoint.

Microphone libraries are optional (``python -m pip install "sounddevice>=0.4" "numpy>=1.24"``) and are
imported only when a recording starts. Transcription uses the standard library
like the planner provider.
"""

from __future__ import annotations

import io
import json
import os
import urllib.error
import urllib.request
import uuid
import wave
from typing import Callable

from .errors import VoiceError
from .providers.openai_compatible import (
    DEFAULT_BASE_URL,
    DEFAULT_TIMEOUT,
    HttpTransport,
    _default_transport,
    _redact_secret,
)

DEFAULT_STT_MODEL = "whisper-1"
DEFAULT_SAMPLE_RATE = 16000


def record_wav(seconds: float = 5.0, samplerate: int = DEFAULT_SAMPLE_RATE) -> bytes:
    """Record ``seconds`` of mono 16-bit audio from the default microphone."""
    if not 0.5 <= seconds <= 30.0:
        raise VoiceError("Recording length must be between 0.5 and 30 seconds.")
    try:
        import numpy as np  # noqa: F401
        import sounddevice as sd
    except Exception as exc:
        raise VoiceError(
            "Voice input needs the optional audio dependencies. Install them with "
            '`python -m pip install "sounddevice>=0.4" "numpy>=1.24"` and try again. '
            f"Underlying error: {exc}"
        ) from exc
    try:
        frames = sd.rec(
            int(seconds * samplerate),
            samplerate=samplerate,
            channels=1,
            dtype="int16",
        )
        sd.wait()
    except Exception as exc:
        raise VoiceError(
            "Could not record from the microphone. Check that one is connected and "
            f"that Lowgear may use it. Underlying error: {exc}"
        ) from exc
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(samplerate)
        wav.writeframes(frames.tobytes())
    return buffer.getvalue()


def record_until_release(stop_event, samplerate: int = DEFAULT_SAMPLE_RATE) -> bytes:
    """Record from the microphone until ``stop_event`` is set (push-to-talk)."""
    try:
        import numpy as np  # noqa: F401
        import sounddevice as sd
    except Exception as exc:
        raise VoiceError('Push-to-talk needs the voice extra: python -m pip install "sounddevice>=0.4" "numpy>=1.24".') from exc
    chunks: list[bytes] = []

    def callback(indata, frames, time_info, status):  # noqa: ANN001
        chunks.append(bytes(indata))

    try:
        with sd.RawInputStream(samplerate=samplerate, channels=1, dtype="int16", callback=callback):
            # Bound the recording even if a global key-up event is lost.
            stop_event.wait(60)
    except Exception as exc:
        raise VoiceError(f"Could not record from the microphone: {exc}") from exc
    pcm = b"".join(chunks)
    if len(pcm) < 2:
        raise VoiceError("No audio was captured. Hold the key a little longer and try again.")
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(samplerate)
        wav.writeframes(pcm)
    return buffer.getvalue()


def _multipart_body(wav_bytes: bytes, model: str, boundary: str) -> bytes:
    parts = [
        (
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="model"\r\n\r\n'
            f"{model}\r\n"
        ).encode("utf-8"),
        (
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="file"; filename="goal.wav"\r\n'
            "Content-Type: audio/wav\r\n\r\n"
        ).encode("utf-8")
        + wav_bytes
        + b"\r\n",
        f"--{boundary}--\r\n".encode("ascii"),
    ]
    return b"".join(parts)


def transcribe_wav(
    wav_bytes: bytes,
    *,
    model: str | None = None,
    base_url: str | None = None,
    api_key: str | None = None,
    timeout: float = DEFAULT_TIMEOUT,
    transport: HttpTransport | None = None,
) -> str:
    """Send a WAV clip to ``{base_url}/audio/transcriptions`` and return its text."""
    if not wav_bytes:
        raise VoiceError("The recording was empty.")
    resolved_model = (model or os.environ.get("LOWGEAR_STT_MODEL") or DEFAULT_STT_MODEL).strip()
    resolved_base = (base_url or os.environ.get("LOWGEAR_BASE_URL") or DEFAULT_BASE_URL).strip()
    resolved_key = (api_key if api_key is not None else os.environ.get("LOWGEAR_API_KEY")) or None
    resolved_key = resolved_key.strip() if resolved_key else None
    endpoint = f"{resolved_base.rstrip('/')}/audio/transcriptions"

    boundary = f"----lowgear{uuid.uuid4().hex}"
    body = _multipart_body(wav_bytes, resolved_model, boundary)
    headers = {
        "Content-Type": f"multipart/form-data; boundary={boundary}",
        "Accept": "application/json",
    }
    if resolved_key:
        headers["Authorization"] = f"Bearer {resolved_key}"
    request = urllib.request.Request(endpoint, data=body, headers=headers, method="POST")
    send = transport or _default_transport
    try:
        raw = send(request, timeout)
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read(400).decode("utf-8", errors="replace")
        except Exception:
            pass
        detail = _redact_secret(" ".join(detail.split())[:300], resolved_key)
        suffix = f" Response: {detail}" if detail else ""
        hint = ""
        if exc.code in {401, 403}:
            hint = " Check LOWGEAR_API_KEY and that the speech model is enabled."
        elif exc.code == 404:
            hint = (
                " This endpoint may not support /audio/transcriptions; set "
                "LOWGEAR_STT_MODEL and LOWGEAR_BASE_URL to a compatible server."
            )
        raise VoiceError(f"Speech-to-text failed with HTTP {exc.code}.{hint}{suffix}".rstrip()) from exc
    except urllib.error.URLError as exc:
        reason = _redact_secret(str(exc.reason), resolved_key)
        raise VoiceError(f"Could not reach the speech-to-text endpoint: {reason}") from exc
    except TimeoutError as exc:
        raise VoiceError(f"Speech-to-text timed out after {timeout:g}s.") from exc
    except OSError as exc:
        raise VoiceError(
            f"Speech-to-text request failed: {_redact_secret(str(exc), resolved_key)}"
        ) from exc

    try:
        response = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise VoiceError("The speech-to-text endpoint returned a non-JSON response.") from exc
    if not isinstance(response, dict):
        raise VoiceError("The speech-to-text endpoint returned an unexpected response shape.")
    if "error" in response and "text" not in response:
        error = response["error"]
        message = error.get("message") if isinstance(error, dict) else str(error)
        raise VoiceError(
            "The speech-to-text endpoint reported an error: "
            + _redact_secret(str(message)[:300], resolved_key)
        )
    text = response.get("text")
    if not isinstance(text, str) or not text.strip():
        raise VoiceError("The speech-to-text endpoint returned no text. Try speaking again.")
    return " ".join(text.split())


def capture_voice_goal(
    seconds: float = 5.0,
    *,
    model: str | None = None,
    base_url: str | None = None,
    api_key: str | None = None,
    transport: HttpTransport | None = None,
    recorder: Callable[[float], bytes] | None = None,
) -> str:
    """Record a clip and transcribe it into a goal. Raises ``VoiceError`` on failure."""
    if not 1.0 <= seconds <= 15.0:
        raise VoiceError("Voice goals must record between 1 and 15 seconds.")
    record = recorder or record_wav
    wav_bytes = record(seconds)
    return transcribe_wav(
        wav_bytes,
        model=model,
        base_url=base_url,
        api_key=api_key,
        transport=transport,
    )
