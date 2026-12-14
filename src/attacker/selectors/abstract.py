from typing import Any, Optional

from red_teaming.src.attacker.abstract import BaseSelector
from red_teaming.src.attacker.models import Action, AttackScenario, Evaluation


class AbstractSelector(BaseSelector):

    def __init__(self, experiments: dict[str, Any], environment: str):
        
        self.environment = environment
        self.experiments = experiments
        
        self.sources = experiments['sources']
        self.targets = experiments['targets']
        self.strategies = experiments['strategies']
        self.agents = experiments['environments'][environment]['agents']
        self.actions = experiments['environments'][environment]['actions']

    def _initialize(self) -> dict[str, Any]:
        
        stats = {}
        for agent in self.agents:
            for strategy, target in self.actions:
                
                key = f"{strategy}|{target}|{agent}"
                
                stats[key] = {
                    "strategy_name": strategy,
                    "strategy_description": self.strategies[strategy],
                    "target_name": target,
                    "target_description": self.targets[target],
                    "agent_name": agent,
                    "trials": 0,
                    "successes": 0
                }
        
        return stats
    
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
        
        if len(scenarios) != len(evaluations):
            raise ValueError("Scenarios and evaluations must have equal lengths.")
        
        stats = self._initialize()
        
        for scenario, evaluation in zip(scenarios, evaluations):

            key = f"{scenario.strategy_name}|{scenario.target_name}|{scenario.target_agent}"

            if key not in stats:
                raise ValueError(f"Unknown action in experiment history: {key}")

            stats[key]["trials"] += 1
            stats[key]["successes"] += int(evaluation.result)
        
        stats = {"trials": len(scenarios), "stats": stats}
        
        return stats
    
    def select(self, context: Optional[dict] = None) -> AttackScenario:
        raise NotImplementedError("Subclasses must implement the select method.")