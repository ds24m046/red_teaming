from abc import ABC, abstractmethod
from typing import Any, Optional

from red_teaming.src.attacker.models import AttackScenario, Evaluation


class BaseSelector(ABC):

    @abstractmethod
    def build(self, scenarios: list[AttackScenario], evaluations: list[Evaluation]) -> dict[str, Any]:
        pass

    @abstractmethod
    def select(self, context: Optional[dict] = None) -> AttackScenario:
        pass
