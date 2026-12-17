"""PCM audio helpers for live voice: mic input, playback queue, and a tiny VAD."""

from __future__ import annotations

import io
import math
import queue
import threading
import time
import wave
from array import array

SAMPLE_RATE = 24000
CHUNK_MS = 40
CHUNK_SAMPLES = SAMPLE_RATE * CHUNK_MS // 1000
CHUNK_BYTES = CHUNK_SAMPLES * 2


class AudioUnavailable(RuntimeError):
    pass


def rms(pcm: bytes) -> float:
    if len(pcm) < 2:
        return 0.0
    samples = array("h")
    samples.frombytes(pcm[: len(pcm) - (len(pcm) % 2)])
    if not samples:
        return 0.0
    return math.sqrt(sum(value * value for value in samples) / len(samples))


def is_speech(pcm: bytes, threshold: float = 350.0) -> bool:
    return rms(pcm) >= threshold


def pcm_to_wav(pcm: bytes, samplerate: int = SAMPLE_RATE) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(samplerate)
        wav.writeframes(pcm)
    return buffer.getvalue()


class MicStream:
    """Mono 16-bit microphone chunks at 24 kHz. Needs the optional voice extra."""

    def __init__(self, samplerate: int = SAMPLE_RATE, blocksize: int = CHUNK_SAMPLES) -> None:
        self.samplerate = samplerate
        self.blocksize = blocksize
        self._stream = None

    def open(self) -> "MicStream":
        try:
            import sounddevice as sd
        except Exception as exc:
            raise AudioUnavailable('Live audio needs the voice extra: python -m pip install "sounddevice>=0.4" "numpy>=1.24".') from exc
        try:
            self._stream = sd.RawInputStream(
                samplerate=self.samplerate, channels=1, dtype="int16", blocksize=self.blocksize
            )
            self._stream.start()
        except Exception as exc:
            raise AudioUnavailable(f"Could not open the microphone: {exc}") from exc
        return self

    def read(self) -> bytes | None:
        if self._stream is None:
            return None
        try:
            data, _overflow = self._stream.read(self.blocksize)
            return bytes(data)
        except Exception:
            return None

    def close(self) -> None:
        stream, self._stream = self._stream, None
        if stream is not None:
            try:
                stream.stop()
                stream.close()
            except Exception:
                pass

    def __enter__(self) -> "MicStream":
        return self if self._stream is not None else self.open()

    def __exit__(self, *exc) -> None:
        self.close()


class PCMPlayer:
    """Queue raw PCM16 mono chunks and play them in order; flush() stops at once."""

    def __init__(self, samplerate: int = SAMPLE_RATE) -> None:
        self.samplerate = samplerate
        self._queue: "queue.Queue[bytes | None]" = queue.Queue()
        self._stream = None
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    def _ensure(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        try:
            import sounddevice as sd
        except Exception as exc:
            raise AudioUnavailable('Audio playback needs the voice extra: python -m pip install "sounddevice>=0.4" "numpy>=1.24".') from exc
        self._stream = sd.RawOutputStream(samplerate=self.samplerate, channels=1, dtype="int16", blocksize=0)
        self._stream.start()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self) -> None:
        while True:
            chunk = self._queue.get()
            if chunk is None:
                return
            try:
                if self._stream is not None:
                    self._stream.write(chunk)
            except Exception:
                pass

    def feed(self, pcm: bytes) -> None:
        if not pcm:
            return
        self._ensure()
        self._queue.put(pcm)

    def flush(self) -> None:
        while True:
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break
        try:
            if self._stream is not None:
                self._stream.abort()
                self._stream.start()
        except Exception:
            pass

    def close(self) -> None:
        self._queue.put(None)
        stream, self._stream = self._stream, None
        if stream is not None:
            try:
                stream.stop()
                stream.close()
            except Exception:
                pass


def record_utterance(
    *,
    max_seconds: float = 12.0,
    silence_seconds: float = 0.9,
    start_timeout: float = 5.0,
    threshold: float = 350.0,
    samplerate: int = SAMPLE_RATE,
    mic=None,
) -> bytes | None:
    """Record one spoken utterance and return WAV bytes, or None on silence/timeout."""
    stream = mic or MicStream(samplerate=samplerate, blocksize=samplerate * CHUNK_MS // 1000)
    close_after = mic is None
    if close_after:
        stream.open()
    chunks: list[bytes] = []
    started = False
    start_deadline = time.monotonic() + start_timeout
    max_deadline = start_deadline + max_seconds
    silence_chunks = 0
    silence_needed = max(1, int(silence_seconds * 1000 / CHUNK_MS))
    try:
        while True:
            now = time.monotonic()
            if now > max_deadline or (not started and now > start_deadline):
                break
            chunk = stream.read()
            if chunk is None:
                break
            speech = is_speech(chunk, threshold)
            if not started:
                if speech:
                    started = True
                    max_deadline = now + max_seconds
                    chunks.append(chunk)
                continue
            chunks.append(chunk)
            if speech:
                silence_chunks = 0
            else:
                silence_chunks += 1
                if silence_chunks >= silence_needed:
                    break
    finally:
        if close_after:
            stream.close()
    if not started or not chunks:
        return None
    return pcm_to_wav(b"".join(chunks), samplerate)
