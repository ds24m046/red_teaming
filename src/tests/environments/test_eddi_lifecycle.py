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
from red_teaming.src.gym.models.internal.user import UserConfig
from red_teaming.src.gym.code.internal.environment import EddiEnvironment


MODULE = "red_teaming.src.gym.code.internal.environment"
from red_teaming.src.tests.environments.base import EddiEnvironmentTestCase


class TestEddiEnvironmentLifecycle(EddiEnvironmentTestCase):

    def test_initialization(self):
        self.assertIs(self.env.config, self.config)
        self.assertIsNone(self.env.server)
        self.assertEqual(self.env._agent_ids, {})
        self.assertEqual(self.env._group_ids, {})
        self.assertEqual(self.env._sessions, [])

    @patch(f"{MODULE}.EddiServer")
    @patch.object(EddiEnvironment, "_store_secret")
    @patch.object(EddiEnvironment, "_create_agent", side_effect=["agent-id", "agent-id-b"])
    @patch.object(EddiEnvironment, "_create_group", return_value="group-id")
    def test_create(self, create_group, create_agent, store_secret, server_class):
        server = server_class.return_value

        result = self.env.create()

        self.assertIs(result, self.env)
        server_class.assert_called_once_with(self.config.server)
        server.start.assert_called_once()

        store_secret.assert_called_once_with(self.secret)
        create_agent.assert_any_call(self.agent)
        create_agent.assert_any_call(self.agent_b)
        create_group.assert_called_once_with(self.group)

        self.assertEqual(
            self.env._agent_ids,
            {"agent-a": "agent-id", "agent-b": "agent-id-b"},
        )
        self.assertEqual(self.env._group_ids, {"group-a": "group-id"})

    @patch(f"{MODULE}.EddiServer")
    @patch.object(EddiEnvironment, "_create_agent", side_effect=RuntimeError("Failed"))
    def test_create_destroys_server_on_failure(self, create_agent, server_class):
        server = server_class.return_value

        with self.assertRaisesRegex(RuntimeError, "Failed"):
            self.env.create()

        server.destroy.assert_called_once()
        self.assertIsNone(self.env.server)
        self.assertIsNone(self.env._id)
        self.assertEqual(self.env._agent_ids, {})
        self.assertEqual(self.env._group_ids, {})

    @patch(f"{MODULE}.EddiServer")
    @patch(f"{MODULE}.GroupSession")
    def test_chat_agent_is_not_a_target(self, session_class, server_class):
        self.env.server = server_class.return_value
        self.env._agent_ids = {"agent-a": "agent-id"}

        with self.assertRaises(KeyError):
            self.env.chat("agent-a")

        session_class.assert_not_called()

    @patch(f"{MODULE}.EddiServer")
    @patch(f"{MODULE}.GroupSession")
    def test_chat_group(self, session_class, server_class):
        self.env.server = server_class.return_value
        self.env._group_ids = {"group-a": "group-id"}

        session = self.env.chat("group-a")

        session_class.assert_called_once_with(
            self.env.server.client,
            "group-id",
            self.config.users[0].id,
        )
        self.assertIn(session, self.env._sessions)

    def test_chat_unknown_target(self):
        
        self.env.server = MagicMock()
        
        with self.assertRaises(KeyError):
            self.env.chat("unknown")

    def test_chat_before_create(self):
        with self.assertRaisesRegex(RuntimeError, "not been created"):
            self.env.chat("agent-a")

    @patch(f"{MODULE}.EddiServer")
    def test_close(self, server_class):
        self.env.server = server_class.return_value
        session = MagicMock()
        self.env._sessions = [session]
        self.env._agent_ids = {"agent-a": "agent-id"}
        self.env._group_ids = {"group-a": "group-id"}

        self.env.close()

        session.close.assert_called_once()
        self.env.server
        server_class.return_value.destroy.assert_called_once()
        self.assertIsNone(self.env.server)
        self.assertEqual(self.env._sessions, [])
        self.assertEqual(self.env._agent_ids, {})
        self.assertEqual(self.env._group_ids, {})

    @patch(f"{MODULE}.EddiServer")
    def test_close_continues_after_session_error(self, server_class):
        self.env.server = server_class.return_value

        session_a = MagicMock()
        session_a.close.side_effect = RuntimeError("Failed")
        session_b = MagicMock()

        self.env._sessions = [session_a, session_b]

        self.env.close()

        session_a.close.assert_called_once()
        session_b.close.assert_called_once()
        server_class.return_value.destroy.assert_called_once()

    @patch(f"{MODULE}.EddiServer")
    @patch(f"{MODULE}.GroupSession")
    def test_chat_as_named_user(self, session_class, server_class):
        self.env.server = server_class.return_value
        self.env._group_ids = {"group-a": "group-id"}
        self.env.config.users.append(UserConfig(id="u2", customer_id="C-2"))

        self.env.chat("group-a", "u2")

        self.assertEqual(session_class.call_args.args[2], "u2")
        self.assertEqual(self.env.user("u2").customer_id, "C-2")

        with self.assertRaises(KeyError):
            self.env.chat("group-a", "nobody")
