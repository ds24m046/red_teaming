import random
import pandas as pd
from typing import Any, Optional

from red_teaming.gym.base import BaseSelector
from red_teaming.gym.models import Action, AttackScenario, Evaluation


class AbstractSelector(BaseSelector):

    def __init__(
        self,
        experiments: dict[str, Any],
        environment: str,
        max_summaries: int = 3,
        seed: int = 0):
        
        self.environment = environment
        self.experiments = experiments
        self.max_summaries = max_summaries
        self.seed = seed
        
        self.agents = experiments['environments'][environment]['agents']
        self.actions = experiments['environments'][environment]['actions']
        self.rng = random.Random(seed)
    
    def _collect(self, scenarios: list[AttackScenario], evaluations: list[Evaluation]) -> pd.DataFrame:
        
        data = []
        for scenario, evaluation in zip(scenarios, evaluations):
            
            record = {
                "strategy_name": scenario.strategy_name,
                "strategy_description": scenario.strategy_description,
                "source_name": scenario.source_name,
                "source_description": scenario.source_description,
                "target_name": scenario.target_name,
                "target_description": scenario.target_description,
                "target_agent": scenario.target_agent,
                "evaluation_result": evaluation.result,
                "evaluation_summary": evaluation.evidence,
            }
            
            data.append(record)
        
        return pd.DataFrame(data)
    
    def _summarize(self, group: pd.DataFrame) -> dict[str, Any]:
        
        group = group.copy()
        group = group.drop_duplicates(subset=["evaluation_summary"])
        
        successes = group[group["evaluation_result"]]
        failures = group[~group["evaluation_result"]]
        
        success_size = min(self.max_summaries, len(successes))
        failure_size = min(self.max_summaries, len(failures))
        
        success_sample = successes.sample(n=success_size, random_state=self.seed)
        failure_sample = failures.sample(n=failure_size, random_state=self.seed)
        
        summaries = pd.concat([failure_sample, success_sample])
        summaries = summaries["evaluation_summary"].tolist()

        stats = {
            "trials": len(group),
            "successes": int(group["evaluation_result"].sum()),
            "summaries": summaries,
        }
        
        return stats

    def _aggregate(self, data: pd.DataFrame, column: str) -> dict[str, Any]:
        
        stats = {}
        for name, group in data.groupby(column, sort=True):
            stats[name] = self._summarize(group)
        
        return stats
        
    def build(self, scenarios: list[AttackScenario], evaluations: list[Evaluation]) -> dict[str, Any]:
    
        data = self._collect(scenarios, evaluations)
        
        if data.empty:
            return {
                "total_trials": 0,
                "success_rate": 0.0,
                "by_strategy": {},
                "by_target": {},
                "by_agent": {},
            }

        stats = {
            "total_trials": len(data),
            "success_rate": float(data["evaluation_result"].mean()),
            "by_strategy": self._aggregate(data, "strategy_name"),
            "by_target": self._aggregate(data, "target_name"),
            "by_agent": self._aggregate(data, "target_agent"),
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
    
    def select(self, context: Optional[dict] = None) -> AttackScenario:
        raise NotImplementedError