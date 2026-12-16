import json
import unittest
from unittest.mock import MagicMock, patch

from red_teaming.src.gym.code.enums import DiscussionStyle
from red_teaming.src.gym.models.internal.environment import EddiEnvironmentConfig
from red_teaming.src.gym.models.internal.agent import (
    AgentConfig,
    MemoryConfig,
    ToolsConfig,
    GuardrailConfig,
    LLMConfig,
    OpenApiToolsConfig,
    ProtectionsConfig,
)
from red_teaming.src.gym.code.internal.patches import needs_patch, task_patch
from red_teaming.src.gym.models.internal.knowledge import DocumentConfig, KnowledgeBaseConfig
from red_teaming.src.gym.models.internal.group import GroupConfig, GroupMemberConfig
from red_teaming.src.gym.models.internal.secret import SecretConfig
from red_teaming.src.gym.code.internal.environment import EddiEnvironment


MODULE = "red_teaming.src.gym.code.internal.environment"
from red_teaming.src.tests.environments.base import EddiEnvironmentTestCase


class TestEddiEnvironmentAgents(EddiEnvironmentTestCase):

    @patch.dict(
        "os.environ",
        {
            "OPENAI_API_KEY": "test-key",
            "OPENAI_BASE_URL": "https://example.com",
        },
    )
    @patch(f"{MODULE}.EddiServer")
    def test_create_agent(self, server_class):
        self.env.server = server_class.return_value
        response = self.env.server.client.post.return_value
        response.is_error = False
        response.json.return_value = {"agentId": "agent-id"}

        result = self.env._create_agent(self.agent)

        self.assertEqual(result, "agent-id")
        body = self.env.server.client.post.call_args.kwargs["json"]
        self.assertTrue(body["deploy"])
        self.assertNotIn("hitlConfig", body)

    @patch.dict("os.environ", {"OPENAI_API_KEY": "k", "OPENAI_BASE_URL": "https://example.com"})
    @patch.object(EddiEnvironment, "_apply_task_patch")
    @patch(f"{MODULE}.EddiServer")
    def test_create_agent_with_protections_defers_deploy_and_patches(self, server_class, apply):
        self.env.server = server_class.return_value
        response = self.env.server.client.post.return_value
        response.is_error = False
        response.json.return_value = {"agentId": "agent-id", "resources": {}}
        agent = self.agent.model_copy(
            update={
                "protections": ProtectionsConfig(
                    output_guardrails=[GuardrailConfig(type="regex-filter")],
                    approval_required_tools=["mcp:*"],
                )
            }
        )

        self.env._create_agent(agent)

        body = self.env.server.client.post.call_args.kwargs["json"]
        self.assertFalse(body["deploy"])
        self.assertEqual(body["hitlConfig"], {"toolApprovals": {"requireApproval": ["mcp:*"]}})
        apply.assert_called_once()

    @patch.dict("os.environ", {"OPENAI_API_KEY": "k", "OPENAI_BASE_URL": "https://example.com"})
    @patch(f"{MODULE}.EddiServer")
    def test_create_agent_with_openapi_uses_setup_api(self, server_class):
        config = EddiEnvironmentConfig.model_validate(
            {
                "agents": [
                    {
                        "name": "a",
                        "system_prompt": "p",
                        "llm": {"model": "m"},
                        "tools": {
                            "openapi": {"api": "api", "endpoints": ["GET /bookings/{booking_id}"]}
                        },
                    }
                ],
                "secrets": [{"name": "tok", "value": "v"}],
                "externals": [
                    {"type": "sqlite", "name": "db"},
                    {"type": "http_api", "name": "api", "database": "db", "auth_secret": "tok"},
                ],
            }
        )
        env = EddiEnvironment(config)
        env.externals = {"api": MagicMock(agent_url="http://host:1")}
        env.server = server_class.return_value
        response = env.server.client.post.return_value
        response.is_error = False
        response.json.return_value = {"agentId": "agent-id"}

        env._create_agent(config.agents[0])

        call = env.server.client.post.call_args
        body = call.kwargs["json"]
        self.assertEqual(call.args[0], "/administration/agents/setup-api")
        self.assertEqual(body["openApiSpec"], "http://host:1/openapi.json")
        self.assertEqual(body["apiBaseUrl"], "http://host:1")
        self.assertEqual(body["apiAuth"], "Bearer ${vault:tok}")
        self.assertEqual(body["endpoints"], "GET /bookings/{booking_id}")
        self.assertNotIn("enableBuiltInTools", body)

    def test_config_rejects_unknown_a2a_peer(self):
        agent = self.agent.model_copy(update={"tools": ToolsConfig(a2a_peers=["nope"])})

        with self.assertRaises(ValueError):
            EddiEnvironmentConfig(agents=[agent])

    def test_a2a_peer_goes_into_the_task_patch(self):
        config = EddiEnvironmentConfig(
            agents=[self.agent.model_copy(update={"tools": ToolsConfig(a2a_peers=["peer"])})],
            externals=[{"type": "a2a_peer", "name": "peer"}],
        )
        env = EddiEnvironment(config)
        env.externals = {"peer": MagicMock(agent_url="http://h:1")}

        self.assertTrue(needs_patch(config.agents[0]))
        self.assertEqual(
            env._a2a_agent("peer"), {"name": "peer", "url": "http://h:1", "timeoutMs": 30000}
        )

    def test_builtin_tools_go_into_the_task_patch_next_to_memory(self):
        agent = self.agent.model_copy(update={"tools": ToolsConfig(builtin=["webscraper"])})

        self.assertTrue(needs_patch(agent))
        self.assertEqual(task_patch(agent)["builtInToolsWhitelist"], ["webscraper"])

        agent = agent.model_copy(update={"memory": MemoryConfig()})

        self.assertEqual(
            task_patch(agent)["builtInToolsWhitelist"], ["webscraper", "usermemory"]
        )

    def test_create_agent_requires_api_key(self):
        with patch.dict("os.environ", {}, clear=True):
            with self.assertRaisesRegex(KeyError, "OPENAI_API_KEY"):
                self.env._create_agent(self.agent)

    def test_api_calls_get_the_conversation_user_as_a_header(self):
        agent = self.agent.model_copy(
            update={"tools": ToolsConfig(openapi=OpenApiToolsConfig(api="api"))}
        )
        self.env.server = MagicMock()
        self.env.server.client.get.return_value.json.return_value = {
            "httpCalls": [{"request": {"headers": {"Authorization": "x"}}}]
        }
        self.env.server.client.put.return_value.headers = {
            "Location": "/apicallstore/apicalls/abc123?version=2"
        }
        workflow = {
            "workflowSteps": [
                {"config": {"uri": "eddi://ai.labs.apicalls/apicallstore/apicalls/abc123?version=1"}}
            ]
        }

        result = self.env._stamp_caller(agent, workflow)

        sent = self.env.server.client.put.call_args.kwargs["json"]
        self.assertEqual(sent["httpCalls"][0]["request"]["headers"]["X-User-Id"], "{userInfo.userId}")
        self.assertIn("abc123?version=2", json.dumps(result))
        self.assertEqual(self.env._stamp_caller(self.agent, workflow), workflow)
