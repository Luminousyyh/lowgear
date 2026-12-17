"""Planner contract: observation in, one proposed action out."""

from __future__ import annotations

from abc import ABC, abstractmethod

from ..actions import Action
from ..observe import Observation


class Provider(ABC):
    name = "provider"

    @abstractmethod
    def plan(self, observation: Observation) -> Action:
        """Return the next proposed action for this observation."""
