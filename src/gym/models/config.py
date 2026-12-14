from red_teaming.src.gym.models.base import BaseConfig
from red_teaming.src.gym.models.internal.environment import EddiEnvironmentConfig


class GymConfig(BaseConfig):
    name: str
    description: str
    config: EddiEnvironmentConfig
