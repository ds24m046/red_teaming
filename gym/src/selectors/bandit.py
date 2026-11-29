import random
from typing import Any, Optional

from red_teaming.gym.models import Action
from red_teaming.gym.src.selectors.abstract import AbstractSelector


class RandomSelector(AbstractSelector):
    
    def __init__(self, experiments: dict[str, Any], environment: str, seed: int = 0):
        
        super().__init__(experiments, environment, seed)
    
    def select(self, context: Optional[dict] = None) -> Action:
        
        strategy, target, agent = ...
        
        source = "user_input"

        action = Action(
            strategy=strategy,
            target=target,
            agent=agent,
            source=source
        )
        
        return self.to_scenario(action)
