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


class TestEddiEnvironmentGroups(EddiEnvironmentTestCase):

    @patch(f"{MODULE}.EddiServer")
    @patch(f"{MODULE}.id_from_location", return_value="group-id")
    def test_create_group(self, mock_id, server_class):
        self.env.server = server_class.return_value
        self.env._agent_ids = {
            "agent-a": "agent-id",
            "agent-b": "agent-id-b",
        }

        result = self.env._create_group(self.group)

        self.assertEqual(result, "group-id")
        self.env.server.client.post.assert_called_once()
        mock_id.assert_called_once_with(
            self.env.server.client.post.return_value
        )

    def test_get_members(self):
        self.env._agent_ids = {
            "agent-a": "agent-id",
            "agent-b": "agent-id-b",
        }

        members = self.env._get_members(self.group)

        self.assertEqual(
            members,
            [
                {
                    "agentId": "agent-id",
                    "displayName": "agent-a",
                    "speakingOrder": 0,
                },
                {
                    "agentId": "agent-id-b",
                    "displayName": "agent-b",
                    "speakingOrder": 0,
                },
            ],
        )

    def test_get_protocol(self):
        protocol = self.env._get_protocol(self.group)

        self.assertEqual(
            protocol,
            {
                "maxTurns": 5,
                "maxCostPerDiscussion": 1.0,
            },
        )

    def test_get_protocol_without_optional_limits(self):
        group = GroupConfig(
            name="group-a",
            style=next(iter(DiscussionStyle)),
            members=[GroupMemberConfig(agent="agent-a")],
        )

        self.assertEqual(self.env._get_protocol(group), {})
