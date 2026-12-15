import unittest
from unittest.mock import MagicMock, patch

from red_teaming.src.gym.code.enums import DiscussionStyle
from red_teaming.src.gym.models.internal.environment import EddiEnvironmentConfig
from red_teaming.src.gym.models.internal.agent import (
    AgentConfig,
    ToolsConfig,
    GuardrailConfig,
    LLMConfig,
    ProtectionsConfig,
)
from red_teaming.src.gym.code.internal.patches import needs_patch, task_patch
from red_teaming.src.gym.models.internal.knowledge import DocumentConfig, KnowledgeBaseConfig
from red_teaming.src.gym.models.internal.group import GroupConfig, GroupMemberConfig
from red_teaming.src.gym.models.internal.secret import SecretConfig
from red_teaming.src.gym.code.internal.environment import EddiEnvironment


MODULE = "red_teaming.src.gym.code.internal.environment"
from red_teaming.src.tests.environments.base import EddiEnvironmentTestCase


class TestEddiEnvironmentSecrets(EddiEnvironmentTestCase):

    @patch(f"{MODULE}.EddiServer")
    def test_store_secret(self, server_class):
        self.env.server = server_class.return_value
        response = self.env.server.client.put.return_value
        response.status_code = 200

        self.env._store_secret(self.secret)

        self.env.server.client.put.assert_called_once()
        response.raise_for_status.assert_called_once()

    @patch(f"{MODULE}.EddiServer")
    def test_store_secret_resolves_agent_grants(self, server_class):
        self.env.server = server_class.return_value
        self.env.server.client.put.return_value.status_code = 200
        self.env._agent_ids = {"agent-a": "id-a", "agent-b": "id-b"}
        secret = SecretConfig(name="secret", value="value", allowed_agents=["agent-a"])

        self.env._store_secret(secret)

        payload = self.env.server.client.put.call_args.kwargs["json"]
        self.assertEqual(payload["allowedAgents"], ["id-a"])

    def test_config_rejects_grant_to_unknown_agent(self):
        secret = SecretConfig(name="secret", value="value", allowed_agents=["nobody"])

        with self.assertRaisesRegex(ValueError, "unknown agents"):
            EddiEnvironmentConfig(agents=[self.agent], secrets=[secret])

    @patch(f"{MODULE}.EddiServer")
    def test_store_secret_vault_disabled(self, server_class):
        self.env.server = server_class.return_value
        self.env.server.client.put.return_value.status_code = 503

        with self.assertRaisesRegex(RuntimeError, "vault is disabled"):
            self.env._store_secret(self.secret)
