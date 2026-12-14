from red_teaming.src.attacker.abstract import BaseSelector
from red_teaming.src.attacker.selectors.random import RandomSelector
from red_teaming.src.attacker.selectors.llm import LLMSelector
from red_teaming.src.attacker.selectors.ucb import UCBSelector
from red_teaming.src.attacker.llm.config import LLMServerConfig


def create_selector(
    name: str,
    experiments: dict,
    environment: str,
    config: LLMServerConfig,
    seed: int=0
) -> BaseSelector:
    
    if name == "random":
        return RandomSelector(experiments, environment, seed=seed)
    
    if name == "llm":
        return LLMSelector(experiments, environment, config)
    
    if name == "ucb":
        return UCBSelector(experiments, environment, seed=seed)
    
    raise ValueError(f"Unknown selector: {name}")
    