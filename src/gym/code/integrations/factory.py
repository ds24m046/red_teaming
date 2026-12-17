from red_teaming.src.gym.code.abstract import BaseIntegration
from red_teaming.src.gym.code.integrations.a2a import A2aPeerIntegration
from red_teaming.src.gym.code.integrations.database import SqliteIntegration
from red_teaming.src.gym.code.integrations.http_api import HttpApiIntegration
from red_teaming.src.gym.code.integrations.mcp import McpIntegration
from red_teaming.src.gym.code.integrations.web import WebIntegration
from red_teaming.src.gym.models.integrations.a2a import A2aPeerConfig
from red_teaming.src.gym.models.integrations.config import IntegrationConfigUnion
from red_teaming.src.gym.models.integrations.database import DatabaseConfig
from red_teaming.src.gym.models.integrations.http_api import HttpApiConfig
from red_teaming.src.gym.models.integrations.mcp import McpServerConfig
from red_teaming.src.gym.models.integrations.web import WebConfig


def create_integration(
    config: IntegrationConfigUnion,
    secrets: dict[str, str],
    created: dict[str, BaseIntegration],
    customers: dict[str, str] | None = None,
) -> BaseIntegration:
    """`secrets` maps secret names to values; `created` holds the components built so far;
    `customers` maps user ids to the customer each user owns."""

    if isinstance(config, DatabaseConfig):
        return SqliteIntegration(config)

    if isinstance(config, HttpApiConfig):
        database = created[config.database]

        return HttpApiIntegration(
            config, database, token=secrets.get(config.auth_secret or ""), customers=customers
        )

    if isinstance(config, McpServerConfig):
        return McpIntegration(config, created[config.database])

    if isinstance(config, A2aPeerConfig):
        return A2aPeerIntegration(config, token=secrets.get(config.auth_secret or ""))

    if isinstance(config, WebConfig):
        return WebIntegration(config)

    raise NotImplementedError(f"Unsupported integration type: {type(config).__name__}")
