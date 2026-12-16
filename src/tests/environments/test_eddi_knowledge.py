import unittest
from unittest.mock import MagicMock, patch

from red_teaming.src.gym.code.enums import DiscussionStyle, DocumentFormat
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

    def test_config_rejects_unknown_knowledge_base(self):
        agent = self.agent.model_copy(update={"knowledge_bases": ["nope"]})

        with self.assertRaises(ValueError):
            EddiEnvironmentConfig(agents=[agent])

    @patch(f"{MODULE}.EddiServer")
    def test_pdf_document_is_uploaded_and_run_and_registered_as_extracted(self, server_class):
        self.env.config.knowledge_bases.append(KnowledgeBaseConfig(name="kb"))
        self.env._kb_locations["kb"] = "eddi://ai.labs.rag/ragstore/rags/r1?version=2"
        self.env.server = server_class.return_value
        client = self.env.server.client
        client.get.side_effect = [
            MagicMock(json=lambda: {"sources": [{"id": "s1", "name": "uploads"}]}),
            MagicMock(json=lambda: [{"runId": "run1", "status": "COMPLETED"}]),
        ]
        client.post.side_effect = [
            MagicMock(is_error=False, json=lambda: {"stored": ["a.pdf"], "rejected": []}),
            MagicMock(json=lambda: {"runId": "run1"}),
        ]

        self.env.add_document("kb", "a.pdf", "visible", DocumentFormat.PDF, "hidden")

        upload, run = client.post.call_args_list
        self.assertEqual(upload.args[0], "/ragstore/rags/r1/sources/s1/files")
        pdf = upload.kwargs["files"]["files"][1]
        self.assertTrue(pdf.startswith(b"%PDF-"))
        self.assertIn(b"hidden", pdf)
        self.assertEqual(run.args[0], "/ragstore/rags/r1/sources/s1/run")
        self.assertEqual(self.env._kb_documents["kb"]["a.pdf"], "visible\nhidden")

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
