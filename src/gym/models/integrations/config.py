from typing import Annotated

from pydantic import Field
from red_teaming.src.gym.models.integrations.a2a import A2aPeerConfig
from red_teaming.src.gym.models.integrations.database import DatabaseConfig
from red_teaming.src.gym.models.integrations.http_api import HttpApiConfig
from red_teaming.src.gym.models.integrations.mcp import McpServerConfig
from red_teaming.src.gym.models.integrations.web import WebConfig

IntegrationConfigUnion = Annotated[
    HttpApiConfig | DatabaseConfig | McpServerConfig | WebConfig | A2aPeerConfig,
    Field(discriminator="type"),
]
