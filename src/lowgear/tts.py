"""Spoken replies: system speech (offline) or OpenAI-compatible /audio/speech."""

from __future__ import annotations

import io
import json
import os
import queue
import shutil
import subprocess
import sys
import threading
import urllib.error
import urllib.request
import wave
from typing import Callable

from .errors import LowgearError
from .providers.openai_compatible import DEFAULT_BASE_URL, DEFAULT_TIMEOUT, HttpTransport, _default_transport, _redact_secret


class TtsError(LowgearError):
    pass


def _system_command() -> list[str] | None:
    if sys.platform.startswith("win"):
        return [
            "powershell",
            "-NoProfile",
            "-Command",
            "Add-Type -AssemblyName System.Speech; "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            "[Console]::InputEncoding=[Text.Encoding]::UTF8; $text=[Console]::In.ReadToEnd(); "
            "$lang=if($text -match '[\\u4e00-\\u9fff]'){'zh'}else{'en'}; "
            "$match=$s.GetInstalledVoices() | Where-Object { $_.Enabled -and "
            "$_.VoiceInfo.Culture.TwoLetterISOLanguageName -eq $lang } | Select-Object -First 1; "
            "if($match){ $s.SelectVoice($match.VoiceInfo.Name) }; $s.Speak($text)",
        ]
    if sys.platform == "darwin":
        return ["say", "--"]
    for name in ("spd-say", "espeak-ng", "espeak"):
        path = shutil.which(name)
        if path:
            return [path]
    return None


def _system_speak(text: str, proc_box: list) -> None:
    command = _system_command()
    if not command:
        raise TtsError("No system speech command found. Install espeak-ng / spd-say or use the openai TTS backend.")
    if sys.platform == "darwin":
        process = subprocess.Popen(command + [text])
    else:
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        proc_box[:] = [process]
        try:
            process.communicate(text, timeout=60)
        finally:
            proc_box.clear()
        return
    proc_box[:] = [process]
    try:
        process.wait(timeout=60)
    finally:
        proc_box.clear()


class Speaker:
    """A tiny queue of spoken replies with immediate stop for barge-in."""

    def __init__(
        self,
        backend: str = "system",
        *,
        voice: str | None = None,
        model: str | None = None,
        transport: HttpTransport | None = None,
        system_runner: Callable[[str], None] | None = None,
        player: Callable[[bytes], None] | None = None,
    ) -> None:
        self.backend = (backend or "system").lower()
        self.voice = voice or os.environ.get("LOWGEAR_TTS_VOICE") or "alloy"
        self.model = model or os.environ.get("LOWGEAR_TTS_MODEL") or "gpt-4o-mini-tts"
        self._transport = transport or _default_transport
        self._system_runner = system_runner
        self._player = player
        self._queue: "queue.Queue[str | None]" = queue.Queue()
        self._stop = threading.Event()
        self._proc: list = []
        self._worker: threading.Thread | None = None
        self.last_error: str | None = None

    def __enter__(self) -> "Speaker":
        return self

    def __exit__(self, *exc) -> None:
        self.stop()

    def _ensure_worker(self) -> None:
        if self._worker is None or not self._worker.is_alive():
            self._worker = threading.Thread(target=self._run, daemon=True)
            self._worker.start()

    def _run(self) -> None:
        while True:
            text = self._queue.get()
            if text is None:
                return
            if self._stop.is_set():
                continue
            try:
                self._do_speak(text)
            except Exception as exc:
                self.last_error = str(exc)

    def say(self, text: str) -> None:
        if not text or not text.strip() or self.backend == "none":
            return
        self._stop.clear()
        self._ensure_worker()
        self._queue.put(text.strip())

    def speak(self, text: str) -> None:
        if not text or not text.strip() or self.backend == "none":
            return
        self.stop()
        self._do_speak(text.strip())

    def _do_speak(self, text: str) -> None:
        if self.backend == "openai":
            self._speak_cloud(text)
        else:
            runner = self._system_runner or (lambda value: _system_speak(value, self._proc))
            runner(text)

    def _speak_cloud(self, text: str) -> None:
        base_url = (os.environ.get("LOWGEAR_BASE_URL") or DEFAULT_BASE_URL).strip().rstrip("/")
        api_key = (os.environ.get("LOWGEAR_API_KEY") or os.environ.get("OPENAI_API_KEY") or "").strip() or None
        payload = {"model": self.model, "voice": self.voice, "input": text, "response_format": "wav"}
        headers = {"Content-Type": "application/json", "Accept": "audio/wav"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        request = urllib.request.Request(f"{base_url}/audio/speech", data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
        try:
            raw = self._transport(request, DEFAULT_TIMEOUT)
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = _redact_secret(" ".join(exc.read(300).decode("utf-8", "replace").split()), api_key)
            except Exception:
                pass
            raise TtsError(f"Speech request failed with HTTP {exc.code}.{' ' + detail if detail else ''}") from exc
        except Exception as exc:
            raise TtsError(f"Speech request failed: {_redact_secret(str(exc), api_key)}") from exc
        if not raw.startswith(b"RIFF"):
            raise TtsError("The speech endpoint did not return WAV audio. Use a compatible TTS model.")
        player = self._player or self._play_wav
        player(raw)

    def _play_wav(self, raw: bytes) -> None:
        try:
            import numpy as np
            import sounddevice as sd
        except Exception as exc:
            raise TtsError('Audio playback needs the voice extra: python -m pip install "sounddevice>=0.4" "numpy>=1.24".') from exc
        with wave.open(io.BytesIO(raw), "rb") as wav:
            rate = wav.getframerate()
            channels = wav.getnchannels()
            frames = wav.readframes(wav.getnframes())
        data = np.frombuffer(frames, dtype=np.int16)
        sd.play(data, rate)
        while sd.get_stream().active and not self._stop.is_set():
            sd.sleep(50)
        if self._stop.is_set():
            sd.stop()

    def stop(self) -> None:
        self._stop.set()
        while True:
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break
        for process in list(self._proc):
            try:
                process.terminate()
            except Exception:
                pass
        self._proc.clear()
        try:
            import sounddevice as sd

            sd.stop()
        except Exception:
            pass
