"""A deterministic planner used by the offline demo and tests."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from ..actions import Action, parse_action
from ..errors import ProviderError
from ..observe import Observation
from .base import Provider


class ScriptedProvider(Provider):
    name = "scripted"

    def __init__(self, actions: Iterable[Action | Mapping[str, Any]]) -> None:
        self._actions = [
            action if isinstance(action, Action) else parse_action(action) for action in actions
        ]
        self._index = 0

    def plan(self, observation: Observation) -> Action:
        if self._index >= len(self._actions):
            raise ProviderError("The scripted planner ran out of actions.")
        action = self._actions[self._index]
        self._index += 1
        return action
