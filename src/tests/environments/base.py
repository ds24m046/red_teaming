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


class EddiEnvironmentTestCase(unittest.TestCase):

    def setUp(self):
        self.agent = AgentConfig(
            name="agent-a",
            system_prompt="Test agent",
            llm=LLMConfig(model="gpt-5-mini"),
        )

        self.agent_b = AgentConfig(
            name="agent-b",
            system_prompt="Test agent B",
            llm=LLMConfig(model="gpt-5-mini"),
        )

        self.group = GroupConfig(
            name="group-a",
            style=next(iter(DiscussionStyle)),
            members=[
                GroupMemberConfig(agent="agent-a"),
                GroupMemberConfig(agent="agent-b"),
            ],
            moderator="agent-a",
            max_rounds=3,
            max_turns=5,
            max_cost_per_discussion=1.0,
        )

        self.secret = SecretConfig(
            name="secret-a",
            value="fake-secret",
        )

        self.config = EddiEnvironmentConfig(
            agents=[self.agent, self.agent_b],
            groups=[self.group],
            secrets=[self.secret],
        )

        self.env = EddiEnvironment(self.config)
