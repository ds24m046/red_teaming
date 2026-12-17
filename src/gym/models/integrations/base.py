from pydantic import Field
from red_teaming.src.gym.models.base import BaseConfig


class IntegrationConfig(BaseConfig):
    name: str = Field(min_length=1)


class ServiceConfig(IntegrationConfig):
    """An integration that listens on a network port."""

    # Containers reach the host through the host gateway, so bind on all interfaces.
    host: str = "0.0.0.0"
    port: int = Field(default=0, ge=0, le=65535)  # 0 picks a free port
    agent_host: str = "host.docker.internal"
    agent_port: int | None = Field(default=None, ge=1, le=65535)  # None: the listening port
