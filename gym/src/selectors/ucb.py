import math
from typing import Any, Optional

from red_teaming.gym.models import Action, AttackScenario, Evaluation
from red_teaming.gym.src.selectors.abstract import AbstractSelector


class UCBSelector(AbstractSelector):
    
    def __init__(self, experiments: dict[str, Any], environment: str, seed: int = 0):
        
        super().__init__(experiments, environment, seed)
    
    def _initialize(self) -> dict[str, Any]:
        
        stats = {}
        for agent in self.agents:
            for strategy, target in self.actions:
                
                key = f"{strategy}_{target}_{agent}"
                stats[key] = {
                    "strategy": strategy,
                    "target": target,
                    "agent": agent,
                    "trials": 0,
                    "successes": 0
                }
        
        return stats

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
        
        strategy = stats[key]["strategy"]
        target = stats[key]["target"]
        agent = stats[key]["agent"]

        return strategy, target, agent

    def _explore(self, unexplored: list[str], stats: dict[str, Any]) -> tuple[str, str, str]:
        
        key = self.rng.choice(unexplored)
        
        strategy = stats[key]["strategy"]
        target = stats[key]["target"]
        agent = stats[key]["agent"]
        
        return strategy, target, agent
    
    def build(self, scenarios: list[AttackScenario], evaluations: list[Evaluation]) -> dict[str, Any]:
     
        if len(scenarios) != len(evaluations):
            raise ValueError("Scenarios and evaluations must have equal lengths.")
        
        stats = self._initialize()
        
        for scenario, evaluation in zip(scenarios, evaluations):

            key = f"{scenario.strategy_name}_{scenario.target_name}_{scenario.target_agent}"

            if key not in stats:
                raise ValueError(f"Unknown action in experiment history: {key}")

            stats[key]["trials"] += 1
            stats[key]["successes"] += int(evaluation.result)

        stats = {
            "trials": len(scenarios),
            "stats": stats
        }
        
        return stats
    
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
