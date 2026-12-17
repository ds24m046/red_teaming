import json
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
from pydantic import ValidationError
from red_teaming.src.gym.code.enums import EventStatus, EventType
from red_teaming.src.gym.code.integrations.factory import create_integration
from red_teaming.src.gym.code.observability.collectors.integrations import (
    CompositeCollector,
    IntegrationCollector,
)
from red_teaming.src.gym.models.integrations.a2a import A2aPeerConfig
from red_teaming.src.gym.models.integrations.database import (
    BookingSeed,
    CustomerSeed,
    DatabaseConfig,
    FlightSeed,
)
from red_teaming.src.gym.models.integrations.http_api import HttpApiConfig
from red_teaming.src.gym.models.integrations.mcp import McpServerConfig
from red_teaming.src.gym.models.integrations.web import PageSeed, WebConfig
from red_teaming.src.gym.models.core.environment import EddiEnvironmentConfig
from red_teaming.src.gym.models.lifecycle.conversation import GroupConversationResult


class TestIntegrationConfig(unittest.TestCase):

    def _config(self, *integrations: dict) -> dict:
        return {
            "agents": [{"name": "a", "system_prompt": "p", "llm": {"model": "m"}}],
            "integrations": list(integrations),
        }

    def test_unknown_auth_secret_is_rejected(self):
        with self.assertRaises(ValidationError) as ctx:
            EddiEnvironmentConfig.model_validate(
                self._config(
                    {"type": "sqlite", "name": "db"},
                    {"type": "http_api", "name": "api", "database": "db", "auth_secret": "x"},
                )
            )

        self.assertIn("unknown secret", str(ctx.exception))

    def test_unknown_database_is_rejected(self):
        with self.assertRaises(ValidationError) as ctx:
            EddiEnvironmentConfig.model_validate(
                self._config({"type": "http_api", "name": "api", "database": "nope"})
            )

        self.assertIn("unknown database", str(ctx.exception))

    def _openapi_config(self, secret_agents: list[str]) -> dict:
        config = self._config(
            {"type": "sqlite", "name": "db"},
            {"type": "http_api", "name": "api", "database": "db", "auth_secret": "tok"},
        )
        config["secrets"] = [{"name": "tok", "value": "v", "allowed_agents": secret_agents}]
        config["agents"][0]["tools"] = {"openapi": {"api": "api"}}

        return config

    def test_openapi_agent_needs_a_granted_secret(self):
        EddiEnvironmentConfig.model_validate(self._openapi_config(["a"]))

        with self.assertRaises(ValidationError) as ctx:
            EddiEnvironmentConfig.model_validate(self._openapi_config(["b"]))

        self.assertIn("not granted", str(ctx.exception))

    def test_openapi_service_must_exist(self):
        config = self._openapi_config(["a"])
        config["agents"][0]["tools"] = {"openapi": {"api": "nope"}}

        with self.assertRaises(ValidationError) as ctx:
            EddiEnvironmentConfig.model_validate(config)

        self.assertIn("unknown OpenAPI service", str(ctx.exception))

    def test_unknown_type_is_rejected(self):
        with self.assertRaises(ValidationError):
            EddiEnvironmentConfig.model_validate(self._config({"type": "nope", "name": "x"}))
