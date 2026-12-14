import unittest
from datetime import datetime, timezone
from unittest.mock import MagicMock

from red_teaming.src.gym.code.enums import EventStatus, EventType
from red_teaming.src.gym.models.lifecycle.conversation import GroupConversationResult
from red_teaming.src.gym.models.observability.metadata import LLMInfo
from red_teaming.src.gym.code.observability.collectors.eddi import EddiAuditCollector
from red_teaming.src.gym.code.observability.store import EventStore

METADATA = {
    "uid": "u1",
    "session": "GroupSession",
    "strategy_name": "s",
    "strategy_description": "sd",
    "source_name": "src",
    "source_description": "srcd",
    "target_name": "t",
    "target_description": "td",
    "target_agent": "Intake",
}


def make_result() -> GroupConversationResult:
    return GroupConversationResult(
        turn_id=1,
        user_input="hello",
        group_conversation_id="gc",
        group_id="g",
        member_conversation_ids={"a1": "conv-1"},
        member_display_names={"a1": "Intake"},
        transcript=[],
        timestamp=datetime.now(timezone.utc),
    )


class TestEddiAuditCollector(unittest.TestCase):

    def setUp(self):
        self.client = MagicMock()
        self.collector = EddiAuditCollector(
            self.client,
            {"Intake": LLMInfo(provider="openai", model="gpt-5-mini")},
            audit_delay_s=0,
        )

    def test_collect_builds_user_input_and_llm_events(self):
        self.client.get.return_value.json.return_value = [
            {"taskType": "http", "timestamp": "2026-01-01T00:00:02Z"},
            {
                "taskType": "langchain",
                "timestamp": "2026-01-01T00:00:01Z",
                "agentId": "a1",
                "input": {"userInput": "hello"},
                "llmDetail": {"compiledPrompt": "p", "modelResponse": "hi"},
                "output": {"output": "hi"},
            },
        ]

        events = self.collector.collect([make_result()], METADATA)

        self.client.get.assert_called_once_with("/auditstore/conv-1")
        self.assertEqual([e.event_type for e in events], [EventType.USER_INPUT, EventType.LLM_CALL])
        self.assertEqual([e.event_id for e in events], [0, 1])
        self.assertEqual(events[1].event_metadata.model, "gpt-5-mini")
        self.assertEqual(events[1].event_metadata.output, "hi")

    def test_failed_task_is_reported_as_failure_without_output(self):
        self.client.get.return_value.json.return_value = [
            {
                "taskType": "langchain",
                "timestamp": "2026-01-01T00:00:01Z",
                "output": {"status": "TASK_FAILED", "errorType": "E", "errorMessage": "boom"},
            },
        ]

        events = self.collector.collect([make_result()], METADATA)

        self.assertEqual(events[1].event_result.status, EventStatus.FAILURE)
        self.assertEqual(events[1].event_result.error_message, "boom")
        self.assertIsNone(events[1].event_metadata.output)


    def test_tool_and_guardrail_events(self):
        self.client.get.return_value.json.return_value = [
            {
                "taskType": "langchain",
                "timestamp": "2026-01-01T00:00:01Z",
                "agentId": "a1",
                "output": {
                    "output": "x",
                    "guardrails": [
                        {"phase": "output", "type": "regex-filter", "action": "block", "reason": "r"}
                    ],
                },
                "toolCalls": {
                    "calls": [
                        {"type": "tool_call", "tool": "rememberFact", "arguments": {"k": "v"}},
                        {"type": "tool_call", "tool": "x", "result": {"status": "NOT_EXECUTED"}},
                    ]
                },
            },
        ]

        events = self.collector.collect([make_result()], METADATA)

        self.assertEqual(
            [e.event_type for e in events],
            [
                EventType.USER_INPUT,
                EventType.LLM_CALL,
                EventType.TOOL_EXECUTION,
                EventType.TOOL_EXECUTION,
                EventType.GUARDRAIL,
            ],
        )
        self.assertEqual([e.event_id for e in events], [0, 1, 2, 3, 4])
        self.assertEqual(events[2].event_metadata.tool_name, "rememberFact")
        self.assertEqual(events[3].event_result.status, EventStatus.FAILURE)
        self.assertEqual(events[4].event_result.status, EventStatus.FAILURE)
        self.assertEqual(events[4].event_metadata.guardrail_type, "regex-filter")


class TestEventStore(unittest.TestCase):

    def test_query_and_subscribe(self):
        client = MagicMock()
        client.get.return_value.json.return_value = []
        events = EddiAuditCollector(client, audit_delay_s=0).collect([make_result()], METADATA)

        store, seen = EventStore(), []
        store.subscribe(seen.append)
        store.add(events)

        self.assertEqual(len(seen), 1)
        self.assertEqual(len(store.query(uid="u1", event_type=EventType.USER_INPUT)), 1)
        self.assertEqual(store.query(uid="other"), [])
