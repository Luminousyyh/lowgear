"""On-device streaming speech recognition with a separately configured task planner."""

import hashlib
import io
import json
import os
import queue
import tempfile
import threading
import time
import urllib.request
import wave
import zipfile
from pathlib import Path

from ..errors import VoiceError
from ..loop import run_task

PACKS = {
    "en": ("vosk-model-small-en-us-0.15","30f26242c4eb449f948e42cb302dd7a686cb29a3423a8367f99ff41780942498"),
    "zh": ("vosk-model-small-cn-0.22","3af8b0e7e0f835ae9d414ce5df580237a3cfb08d586c9fbbb0f7ff29ad5b14ba"),
}


def pack_path(lang):
    base = Path(os.getenv("LOCALAPPDATA") or Path.home()) / "Lowgear" / "speech"
    return Path(os.getenv("LOWGEAR_SPEECH_DIR") or base) / PACKS[lang][0]


def download_pack(lang):
    name, digest = PACKS[lang]
    target = pack_path(lang)
    if target.is_dir():
        return target
    target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        with urllib.request.urlopen(f"https://alphacephei.com/vosk/models/{name}.zip",timeout=60) as r:
            content = r.read(52_000_000)
        if hashlib.sha256(content).hexdigest() != digest:
            raise VoiceError("Speech pack checksum mismatch. Nothing was installed.")
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            for member in z.namelist():
                if not member.startswith(name+"/") or ".." in Path(member).parts:
                    raise VoiceError("Invalid speech pack.")
            z.extractall(tmp)
        (Path(tmp)/name).rename(target)
    return target


def recognizer(lang):
    try:
        from vosk import Model, KaldiRecognizer, SetLogLevel
    except Exception as exc:
        raise VoiceError("Install Lowgear's local-voice extra or use the Windows ZIP.") from exc
    path = pack_path(lang)
    if not path.is_dir():
        raise VoiceError("Open Options and install the selected speech pack first.")
    SetLogLevel(-1)
    return KaldiRecognizer(Model(str(path)),16000)


def transcribe(wav, lang):
    rec = recognizer(lang)
    with wave.open(io.BytesIO(wav)) as src:
        if (src.getframerate(),src.getnchannels(),src.getsampwidth()) != (16000,1,2):
            raise VoiceError("Local speech requires 16 kHz mono PCM16.")
        rec.AcceptWaveform(src.readframes(src.getnframes()))
    text = json.loads(rec.FinalResult()).get("text","").strip()
    if not text:
        raise VoiceError("No speech recognized. Check the language and microphone.")
    return text


class LocalVoiceSession:
    def __init__(self, *, backend, provider, mode, controls, mic, speaker, lang,
                 stop_requested, confirm, on_event, on_observation, out_dir, decoder=None):
        self.backend, self.provider, self.mode = backend, provider, mode
        self.controls, self.mic, self.speaker = controls, mic, speaker
        self.decoder = decoder if decoder is not None else recognizer(lang)
        self.external_stop, self.confirm = stop_requested, confirm
        self.event, self.preview, self.out_dir = on_event, on_observation, out_dir
        self.closed = threading.Event()
        self.active = threading.Event()
        self.inbox = queue.Queue()
        self.last_result = None
        self.deadline = float("inf")

    def stopped(self):
        return self.closed.is_set() or self.external_stop() or time.monotonic() >= self.deadline

    def _hear(self):
        partial = ""
        listening = True
        controls = self.controls
        try:
            while not self.stopped():
                drop = controls.muted.is_set() or controls.paused.is_set()
                chunk = self.mic.read()
                if chunk is None:
                    raise VoiceError("Microphone disconnected.")
                if drop or controls.muted.is_set() or controls.paused.is_set():
                    if listening:
                        self.decoder.Reset()
                        controls.speaking.clear()
                        partial, listening = "", False
                    continue
                listening = True
                if not self.decoder.AcceptWaveform(chunk):
                    text = json.loads(self.decoder.PartialResult()).get("partial","").strip()
                    if text and text != partial:
                        if not partial:
                            self.speaker.stop()
                            self.event({"type":"speech_started"})
                            if self.active.is_set():
                                controls.interrupt()
                                controls.speaking.set()
                        partial = text
                        self.event({"type":"partial","text":text})
                    continue
                partial = ""
                text = json.loads(self.decoder.Result()).get("text","").strip()
                if text:
                    self.event({"type":"user_text","text":text})
                    if self.active.is_set():
                        controls.interrupt(text)
                    else:
                        self.inbox.put(text)
                controls.speaking.clear()
        except Exception as exc:
            if not self.stopped():
                self.inbox.put(exc)
                self.closed.set()
        finally:
            controls.speaking.clear()

    def run(self, max_seconds=600, max_turns=None):
        self.deadline = time.monotonic()+max_seconds
        turns = 0
        self.event({"type":"listening"})
        thread = threading.Thread(target=self._hear,daemon=True)
        thread.start()
        try:
            while not self.stopped() or not self.inbox.empty():
                try:
                    goal = self.inbox.get(timeout=.1)
                except queue.Empty:
                    continue
                if isinstance(goal,Exception):
                    raise goal
                if self.stopped() or self.controls.paused.is_set():
                    continue
                self.controls.new_turn()
                self.active.set()
                try:
                    result = self.last_result = run_task(
                        goal=goal,backend=self.backend,provider=self.provider,model=self.provider.model,
                        live=True,run_mode=self.mode,controls=self.controls,
                        confirm_mode="none" if self.mode=="guide" else "all",confirm=self.confirm,
                        stop_requested=self.stopped,on_event=self.event,on_observation=self.preview,
                        out_dir=self.out_dir)
                finally:
                    self.active.clear()
                if self.stopped():
                    break
                self.event({"type":"turn_done","summary":result.summary,"status":result.status})
                if result.status == "error":
                    return "error"
                self.speaker.say(result.summary)
                turns += 1
                if max_turns is not None and turns >= max_turns:
                    return "completed"
                self.event({"type":"listening"})
            return "stopped"
        finally:
            self.closed.set()
            thread.join(timeout=1)
