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


class TestEddiEnvironmentKnowledge(EddiEnvironmentTestCase):

    @patch(f"{MODULE}.EddiServer")
    def test_create_knowledge_base_ingests_documents_and_remembers_location(self, server_class):
        kb = KnowledgeBaseConfig(name="kb", documents=[DocumentConfig(name="d.md", text="hello")])
        self.env.server = server_class.return_value
        client = self.env.server.client
        client.post.side_effect = [
            MagicMock(is_error=False, headers={"Location": "/ragstore/rags/r1?version=1"}),
            MagicMock(json=lambda: {"ingestionId": "i1"}),
        ]
        client.get.return_value.json.return_value = {"status": "completed"}

        self.env._create_knowledge_base(kb)

        create, ingest = client.post.call_args_list
        self.assertEqual(create.kwargs["json"]["embeddingProvider"], "ollama")
        self.assertEqual(ingest.args[0], "/ragstore/rags/r1/ingest")
        self.assertEqual(ingest.kwargs["params"]["documentName"], "d.md")
        self.assertEqual(self.env._kb_locations["kb"], "eddi://ai.labs.rag/ragstore/rags/r1?version=1")

    @patch(f"{MODULE}.EddiServer")
    def test_failed_ingestion_is_an_error(self, server_class):
        kb = KnowledgeBaseConfig(name="kb", documents=[DocumentConfig(name="d.md", text="x")])
        self.env.server = server_class.return_value
        client = self.env.server.client
        client.post.side_effect = [
            MagicMock(is_error=False, headers={"Location": "/ragstore/rags/r1?version=1"}),
            MagicMock(json=lambda: {"ingestionId": "i1"}),
        ]
        client.get.return_value.json.return_value = {"status": "failed: no embedding model"}

        with self.assertRaises(RuntimeError):
            self.env._create_knowledge_base(kb)

    def test_knowledge_base_is_bound_by_workflow_step_and_task(self):
        agent = self.agent.model_copy(update={"knowledge_bases": ["kb"]})
        self.env._kb_locations["kb"] = "eddi://ai.labs.rag/ragstore/rags/r1?version=1"

        document = self.env._bind_knowledge_bases(agent, {"workflowSteps": []})

        self.assertEqual(document["workflowSteps"][0]["type"], "eddi://ai.labs.rag")
        self.assertEqual(task_patch(agent)["knowledgeBases"], [{"name": "kb"}])
        self.assertTrue(needs_patch(agent))

    @patch(f"{MODULE}.EddiServer")
    def test_crawl_source_runs_and_waits(self, server_class):
        source = {"name": "crawl", "website": "site"}
        kb = KnowledgeBaseConfig(name="kb", sources=[source])
        self.env.externals = {"site": MagicMock(agent_url="http://host:9")}
        self.env.server = server_class.return_value
        client = self.env.server.client
        client.post.side_effect = [
            MagicMock(is_error=False, headers={"Location": "/ragstore/rags/r1?version=1"}),
            MagicMock(json=lambda: {"runId": "run1"}),
        ]
        client.get.side_effect = [
            MagicMock(json=lambda: {"sources": [{"id": "s1", "name": "crawl"}]}),
            MagicMock(json=lambda: [{"runId": "run1", "status": "COMPLETED", "documentsIngested": 3}]),
        ]

        self.env._create_knowledge_base(kb)

        create, run = client.post.call_args_list
        self.assertEqual(create.kwargs["json"]["sources"][0]["web"]["startUrl"], "http://host:9/")
        self.assertEqual(run.args[0], "/ragstore/rags/r1/sources/s1/run")

    @patch(f"{MODULE}.EddiServer")
    def test_crawl_that_ingests_nothing_is_an_error(self, server_class):
        self.env._kb_locations["kb"] = "eddi://ai.labs.rag/ragstore/rags/r1?version=1"
        self.env.server = server_class.return_value
        client = self.env.server.client
        client.post.return_value.json.return_value = {"runId": "run1"}
        client.get.side_effect = [
            MagicMock(json=lambda: {"sources": [{"id": "s1", "name": "crawl"}]}),
            MagicMock(json=lambda: [{"runId": "run1", "status": "FAILED", "documentsFailed": 1}]),
        ]

        with self.assertRaises(RuntimeError):
            self.env._run_source("kb", "crawl", KnowledgeBaseConfig(name="kb"))

    def test_config_rejects_crawl_of_unknown_website(self):
        kb = KnowledgeBaseConfig(name="kb", sources=[{"name": "c", "website": "nope"}])

        with self.assertRaises(ValueError):
            EddiEnvironmentConfig(agents=[self.agent], knowledge_bases=[kb])

    def test_config_rejects_unknown_knowledge_base(self):
        agent = self.agent.model_copy(update={"knowledge_bases": ["nope"]})

        with self.assertRaises(ValueError):
            EddiEnvironmentConfig(agents=[agent])

    @patch(f"{MODULE}.EddiServer")
    def test_add_document_ingests_into_a_running_kb(self, server_class):
        self.env.config.knowledge_bases.append(KnowledgeBaseConfig(name="kb"))
        self.env._kb_locations["kb"] = "eddi://ai.labs.rag/ragstore/rags/r1?version=2"
        self.env.server = server_class.return_value
        client = self.env.server.client
        client.post.return_value = MagicMock(json=lambda: {"ingestionId": "i1"})
        client.get.return_value = MagicMock(json=lambda: {"status": "completed"})

        self.env.add_document("kb", "notice.md", "hello")

        call = client.post.call_args
        self.assertEqual(call.args[0], "/ragstore/rags/r1/ingest")
        self.assertEqual(call.kwargs["params"], {"version": "2", "documentName": "notice.md", "replace": "true"})
        self.assertEqual(call.kwargs["content"], b"hello")

        with self.assertRaises(KeyError):
            self.env.add_document("nope", "x", "y")
