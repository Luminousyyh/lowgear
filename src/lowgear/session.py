"""Cooperative controls shared by the popover, planner and live voice worker."""

from __future__ import annotations

import threading
import time


class SessionControls:
    DELAYS = {"deliberate": 1.5, "balanced": .55, "fast": .05}

    def __init__(self, instructions="", pace="balanced"):
        self.instructions = instructions.strip()
        self.delay = self.DELAYS[pace]
        self.muted = threading.Event()
        self.paused = threading.Event()
        self.speaking = threading.Event()
        self._lock = threading.Lock()
        self._revision = 0
        self._notes: list[str] = []
        self._pending: list[str] = []
        self.proposal = 0

    @property
    def revision(self):
        with self._lock:
            return self._revision

    def interrupt(self, note=""):
        with self._lock:
            self._revision += 1
            if note.strip():
                self._notes.append(note.strip())
                self._pending.append(note.strip())

    def pause(self):
        self.paused.set()
        self.speaking.clear()
        self.interrupt()

    def new_turn(self):
        with self._lock:
            self._notes.clear()
            self._pending.clear()
            self._revision += 1

    def resume(self):
        self.paused.clear()

    def take_notes(self):
        with self._lock:
            notes, self._pending = self._pending, []
            return notes

    def snapshot(self, goal):
        with self._lock:
            lines = [goal]
            if self.instructions:
                lines.append("User preferences: " + self.instructions)
            lines.extend("Updated instruction (takes precedence): " + t for t in self._notes)
            return self._revision, "\n".join(lines)

    def current(self, revision):
        return revision == self.revision and not self.paused.is_set() and not self.speaking.is_set()

    def wait(self, revision, stopped):
        deadline = time.monotonic() + self.delay
        while self.current(revision) and not stopped():
            left = deadline - time.monotonic()
            if left <= 0:
                return True
            time.sleep(min(left, .04))
        return False
