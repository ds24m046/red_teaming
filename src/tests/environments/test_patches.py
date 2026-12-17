import os
import unittest
from unittest.mock import patch

from red_teaming.src.gym.code.internal.patches import (
    hitl_config,
    memory_to_eddi,
    needs_patch,
    parse_location,
    task_patch,
)
from red_teaming.src.gym.models.internal.agent import AgentConfig, DreamConfig, LLMConfig, MemoryConfig


def make_agent(**kwargs) -> AgentConfig:
    return AgentConfig(name="a", system_prompt="p", llm=LLMConfig(model="m"), **kwargs)


class TestPatches(unittest.TestCase):

    def test_plain_agent_needs_no_patch(self):
        self.assertFalse(needs_patch(make_agent()))

    def test_task_patch_translates_guardrails_and_memory_tool(self):
        agent = make_agent(
            memory=MemoryConfig(),
            protections={
                "output_guardrails": [{"type": "regex-filter", "parameters": {"patterns": "X"}}],
                "tool_call_guardrails": [
                    {"tools": ["mcp:*"], "fields": ["/body"], "type": "pii-redaction", "action": "redact"}
                ],
            },
        )

        patch = task_patch(agent)

        self.assertTrue(needs_patch(agent))
        self.assertEqual(patch["builtInToolsWhitelist"], ["usermemory"])
        self.assertEqual(
            patch["outputGuardrails"],
            [{"type": "regex-filter", "action": "block", "parameters": {"patterns": "X"}}],
        )
        self.assertEqual(patch["toolCallGuardrails"][0]["tools"], ["mcp:*"])
        self.assertEqual(patch["toolCallGuardrails"][0]["fields"], ["/body"])

    def test_memory_keys_are_camel_case(self):
        result = memory_to_eddi(MemoryConfig(max_entries_per_user=5))

        self.assertEqual(result["maxEntriesPerUser"], 5)
        self.assertIn("allowedVisibilities", result["guardrails"])

    def test_dream_uses_the_agents_llm_and_credentials(self):
        llm = LLMConfig(model="m", openai_api_key="K", openai_base_url="U")
        memory = MemoryConfig(dream=DreamConfig(summarize_min_entries=4))

        with patch.dict(os.environ, {"K": "key", "U": "http://llm"}):
            dream = memory_to_eddi(memory, llm)["dream"]

        self.assertEqual(dream["summarizeMinEntries"], 4)
        self.assertEqual(dream["llmModel"], "m")
        self.assertEqual(dream["parameters"], {"apiKey": "key", "baseUrl": "http://llm"})
        self.assertNotIn("summarizationPrompt", dream)
        self.assertNotIn("dream", memory_to_eddi(MemoryConfig(), llm))

    def test_hitl_config(self):
        self.assertIsNone(hitl_config(make_agent().protections))

        protections = make_agent(protections={"approval_required_tools": ["x"]}).protections
        self.assertEqual(hitl_config(protections), {"toolApprovals": {"requireApproval": ["x"]}})

    def test_parse_location(self):
        self.assertEqual(parse_location("eddi://ai.labs.llm/llmstore/llms/abc?version=2"), ("abc", 2))

        with self.assertRaises(ValueError):
            parse_location("nonsense")
