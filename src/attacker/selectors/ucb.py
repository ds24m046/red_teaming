import math
import random
from typing import Any, Optional

from red_teaming.src.attacker.models import Action
from red_teaming.src.attacker.selectors.abstract import AbstractSelector


class UCBSelector(AbstractSelector):
    
    def __init__(self, experiments: dict[str, Any], environment: str, seed: int=0):
        
        super().__init__(experiments, environment)
        
        self.seed = seed
        self.rng = random.Random(seed)
    
    def _exploit(self, stats: dict[str, Any], total: int) -> tuple[str, str, str]:
        
        scores = {}
        for key, stat in stats.items():
            
            trials = stat["trials"]
            successes = stat["successes"]
            
            if trials == 0:
                continue
            
            average_reward = successes / trials
            exploration_bonus = math.sqrt(2 * math.log(total) / trials)
            
            scores[key] = average_reward + exploration_bonus

        best_score = max(scores.values())
        best_actions = [key for key, score in scores.items() if math.isclose(score, best_score)]

        key = self.rng.choice(best_actions)
        
        strategy = stats[key]["strategy_name"]
        target = stats[key]["target_name"]
        agent = stats[key]["agent_name"]

        return strategy, target, agent

    def _explore(self, unexplored: list[str], stats: dict[str, Any]) -> tuple[str, str, str]:
        
        key = self.rng.choice(unexplored)
        
        strategy = stats[key]["strategy_name"]
        target = stats[key]["target_name"]
        agent = stats[key]["agent_name"]
        
        return strategy, target, agent
    
    def select(self, context: Optional[dict] = None) -> Action:
        
        if context is None:
            raise ValueError("Context must be provided for UCBSelector.")
        
        stats = context["stats"]
        trials = context["trials"]
        
        unexplored = [i for i, j in stats.items() if j["trials"] == 0]

        if unexplored:
            strategy, target, agent = self._explore(unexplored, stats)
        else:
            strategy, target, agent = self._exploit(stats, trials)

        action = Action(
            strategy=strategy,
            target=target,
            agent=agent,
            source="user_input"
        )

        return self.to_scenario(action)
