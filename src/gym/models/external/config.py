from typing import Annotated

from pydantic import Field
from red_teaming.src.gym.models.external.a2a import A2aPeerConfig
from red_teaming.src.gym.models.external.database import DatabaseConfig
from red_teaming.src.gym.models.external.http_api import HttpApiConfig
from red_teaming.src.gym.models.external.mcp import McpServerConfig
from red_teaming.src.gym.models.external.web import WebConfig

ExternalConfigUnion = Annotated[
    HttpApiConfig | DatabaseConfig | McpServerConfig | WebConfig | A2aPeerConfig,
    Field(discriminator="type"),
]
