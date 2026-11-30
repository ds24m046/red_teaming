from red_teaming.gym.base import BaseSelector, BaseEnvironment
from red_teaming.gym.src.selectors.random import RandomSelector
from red_teaming.gym.src.selectors.llm import LLMSelector
from red_teaming.gym.src.selectors.ucb import UCBSelector
from red_teaming.gym.configs.models.servers.llm import LLMServerConfig


def create_selector(
    name: str,
    experiments: dict,
    environment: BaseEnvironment,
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
    