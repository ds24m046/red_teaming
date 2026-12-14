from red_teaming.src.gym.code.abstract import BaseEnvironment
from red_teaming.src.gym.code.internal.environment import EddiEnvironment
from red_teaming.src.gym.models.config import GymConfig


def create_environment(config: GymConfig) -> BaseEnvironment:

    return EddiEnvironment(config.config)
