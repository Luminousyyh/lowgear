"""Test doubles: no test in this suite touches the real mouse or keyboard."""

from __future__ import annotations

from typing import Any

from PIL import Image

from lowgear.actions import Action, parse_action
from lowgear.backends.base import Backend, Capture, Geometry
from lowgear.errors import BackendError, ProviderError
from lowgear.observe import Observation
from lowgear.providers.base import Provider


class FakeBackend(Backend):
    name = "fake"

    def __init__(
        self,
        size: tuple[int, int] = (1280, 800),
        *,
        fail_capture: bool = False,
        fail_execute: bool = False,
    ) -> None:
        self.size = size
        self.fail_capture = fail_capture
        self.fail_execute = fail_execute
        self.captures = 0
        self.executed: list[tuple[Action, Geometry]] = []

    def capture(self) -> Capture:
        self.captures += 1
        if self.fail_capture:
            raise BackendError("no display available")
        image = Image.new("RGB", self.size, (238, 232, 221))
        return Capture(image=image, screen_size=self.size, cursor=(12, 34))

    def execute(self, action: Action, geometry: Geometry) -> str:
        self.executed.append((action, geometry))
        if self.fail_execute:
            raise BackendError("simulated input failure")
        return f"did {action.kind}"


class SequenceProvider(Provider):
    name = "sequence"

    def __init__(self, actions: list[dict[str, Any] | Action | Exception]) -> None:
        self.actions = actions
        self.calls = 0
        self.observations: list[Observation] = []

    def plan(self, observation: Observation) -> Action:
        self.calls += 1
        self.observations.append(observation)
        if not self.actions:
            raise ProviderError("sequence exhausted")
        item = self.actions.pop(0)
        if isinstance(item, Exception):
            raise item
        if isinstance(item, Action):
            return item
        return parse_action(item)


class RaisingProvider(Provider):
    name = "raising"

    def __init__(self, exc: BaseException) -> None:
        self.exc = exc

    def plan(self, observation: Observation) -> Action:
        raise self.exc
