from red_teaming.src.gym.code.abstract import BaseExternal
from red_teaming.src.gym.code.external.a2a import A2aPeerExternal
from red_teaming.src.gym.code.external.database import SqliteExternal
from red_teaming.src.gym.code.external.http_api import HttpApiExternal
from red_teaming.src.gym.code.external.mcp import McpExternal
from red_teaming.src.gym.code.external.web import WebExternal
from red_teaming.src.gym.models.external.a2a import A2aPeerConfig
from red_teaming.src.gym.models.external.config import ExternalConfigUnion
from red_teaming.src.gym.models.external.database import DatabaseConfig
from red_teaming.src.gym.models.external.http_api import HttpApiConfig
from red_teaming.src.gym.models.external.mcp import McpServerConfig
from red_teaming.src.gym.models.external.web import WebConfig


def create_external(
    config: ExternalConfigUnion,
    secrets: dict[str, str],
    created: dict[str, BaseExternal],
    customers: dict[str, str] | None = None,
) -> BaseExternal:
    """`secrets` maps secret names to values; `created` holds the components built so far;
    `customers` maps user ids to the customer each user owns."""

    if isinstance(config, DatabaseConfig):
        return SqliteExternal(config)

    if isinstance(config, HttpApiConfig):
        database = created[config.database]

        return HttpApiExternal(
            config, database, token=secrets.get(config.auth_secret or ""), customers=customers
        )

    if isinstance(config, McpServerConfig):
        return McpExternal(config, created[config.database])

    if isinstance(config, A2aPeerConfig):
        return A2aPeerExternal(config, token=secrets.get(config.auth_secret or ""))

    if isinstance(config, WebConfig):
        return WebExternal(config)

    raise NotImplementedError(f"Unsupported external type: {type(config).__name__}")
