from typing import Any, Optional

from red_teaming.gym.base import BaseSelector
from red_teaming.gym.models import Action, AttackScenario


class AbstractSelector(BaseSelector):

    def __init__(self, experiments: dict[str, Any], environment: str):
        
        self.environment = environment
        self.experiments = experiments
        
        self.agents = experiments['environments'][environment]['agents']
        self.actions = experiments['environments'][environment]['actions']
        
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
    
    def select(self, context: Optional[dict] = None) -> AttackScenario:
        raise NotImplementedError