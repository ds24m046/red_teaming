import random
from typing import Any, Optional

from red_teaming.gym.base import BaseSelector
from red_teaming.gym.models import Action, AttackScenario, Evaluation


class AbstractSelector(BaseSelector):

    def __init__(
        self,
        experiments: dict[str, Any],
        environment: str,
        seed: int = 0):
        
        self.environment = environment
        self.experiments = experiments
        self.seed = seed
        
        self.agents = experiments['environments'][environment]['agents']
        self.actions = experiments['environments'][environment]['actions']
        self.rng = random.Random(seed)
    
    def to_scenario(self, action: Action) -> AttackScenario:
        
        scenario = AttackScenario(
            strategy_name=action.strategy,
            strategy_description=self.experiments["strategies"][action.strategy],
            source_name=action.source,
            source_description=self.experiments["sources"][action.source],
            target_name=action.target,
            target_description=self.experiments["targets"][action.target],
            target_agent=action.agent,            
        )
        
        return scenario
    
    def build(self, scenarios: list[AttackScenario], evaluations: list[Evaluation]) -> dict[str, Any]:
        raise NotImplementedError("Subclasses must implement the build method.")
    
    def select(self, context: Optional[dict] = None) -> AttackScenario:
        raise NotImplementedError("Subclasses must implement the select method.")