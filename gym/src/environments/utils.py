from red_teaming.gym.base import BaseEnvironment
from red_teaming.gym.enums import EnvironmentType
from red_teaming.gym.configs.models.gym import GymConfig
from red_teaming.gym.src.environments.eddi import EddiEnvironment
from red_teaming.gym.src.environments.llm import LLMEnvironment


def create_environment(config: GymConfig) -> BaseEnvironment:
    
    if config.environment == EnvironmentType.LLM:
        return LLMEnvironment(config.config)

    if config.environment == EnvironmentType.EDDI:
        return EddiEnvironment(config.config)
    
    raise ValueError(f"Unsupported environment: {config.environment}")
