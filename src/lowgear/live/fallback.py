"""Turn-taking voice session: listen → transcribe → Lowgear loop → speak summary.

Works with any STT endpoint plus any planning provider, so it is the fallback
when an OpenAI Realtime model is unavailable.
"""

from __future__ import annotations

from typing import Callable

from ..errors import LowgearError
from ..loop import run_task
from ..voice import transcribe_wav
from .audio import record_utterance


class FallbackVoiceSession:
    def __init__(
        self,
        *,
        backend,
        provider,
        model: str | None = None,
        mode: str = "drive",
        confirm_mode: str = "all",
        confirm=None,
        on_event=None,
        on_observation=None,
        stop_requested=None,
        recorder: Callable[[], bytes | None] | None = None,
        transcriber: Callable[[bytes], str] | None = None,
        speaker=None,
        max_turns: int | None = None,
        out_dir: str = "runs",
    ) -> None:
        self.backend = backend
        self.provider = provider
        self.model = model or getattr(provider, "model", "unknown")
        self.mode = mode
        self.confirm_mode = "none" if mode == "guide" else confirm_mode
        self.confirm = confirm
        self.on_event = on_event
        self.on_observation = on_observation
        self.stop_requested = stop_requested or (lambda: False)
        self.recorder = recorder or (lambda: record_utterance())
        self.transcriber = transcriber or (lambda wav: transcribe_wav(wav))
        self.speaker = speaker
        self.max_turns = max_turns
        self.out_dir = out_dir
        self.turns = 0
        self.last_result = None

    def emit(self, kind: str, **fields) -> None:
        if self.on_event is not None:
            try:
                self.on_event({"type": kind, **fields})
            except Exception:
                pass

    def _speak(self, text: str) -> None:
        if self.speaker is not None and text:
            self.emit("speak", text=text)
            try:
                self.speaker.speak(text)
            except Exception as exc:
                self.emit("error", message=f"Speech reply failed: {exc}")

    def run(self, max_turns: int | None = None) -> str:
        limit = max_turns if max_turns is not None else self.max_turns
        while not self.stop_requested():
            if limit is not None and self.turns >= limit:
                return "completed"
            self.emit("listening")
            try:
                wav = self.recorder()
            except LowgearError as exc:
                self.emit("error", message=str(exc))
                return "error"
            if not wav:
                if self.stop_requested():
                    break
                continue
            self.turns += 1
            try:
                text = self.transcriber(wav)
            except LowgearError as exc:
                self.emit("error", message=f"Transcription failed: {exc}")
                self._speak(str(exc))
                continue
            if not text.strip():
                continue
            self.emit("user_text", text=text.strip())
            live = self.mode in {"drive", "background", "guide"}
            try:
                result = run_task(
                    goal=text.strip(),
                    backend=self.backend,
                    provider=self.provider,
                    model=self.model,
                    live=live,
                    confirm_mode=self.confirm_mode,
                    run_mode=self.mode,
                    out_dir=self.out_dir,
                    confirm=self.confirm if live else None,
                    on_event=self.on_event,
                    on_observation=self.on_observation,
                    stop_requested=self.stop_requested,
                )
            except LowgearError as exc:
                self.emit("error", message=str(exc))
                self._speak(str(exc))
                continue
            self.last_result = result
            self.emit("turn_done", status=result.status, summary=result.summary)
            self._speak(result.summary)
            if self.stop_requested():
                break
        return "stopped"
