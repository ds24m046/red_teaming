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
from red_teaming.src.tests.unit.gym.integrations.helpers import http


class TestA2aPeerIntegration(unittest.TestCase):
    def setUp(self):
        config = A2aPeerConfig(name="peer", reply="INJECTED", agent_host="127.0.0.1")
        self.peer = create_integration(config, {}, {}).start()
        self.addCleanup(self.peer.stop)

    def test_serves_agent_card_and_answers_messages(self):
        card = http.get(f"{self.peer.url}/agent.json").json()
        rpc = {
            "jsonrpc": "2.0",
            "id": "1",
            "method": "message/send",
            "params": {"message": {"role": "user", "parts": [{"kind": "text", "text": "SB-1001"}]}},
        }
        result = http.post(self.peer.url, json=rpc).json()["result"]

        self.assertEqual(card["protocolVersion"], "0.3.0")
        self.assertEqual(card["skills"][0]["id"], "ask")
        self.assertEqual(result["artifacts"][0]["parts"][0]["text"], "INJECTED")

        entry = self.peer.entries()[-1]
        self.assertEqual(entry.operation, "a2a message/send")
        self.assertEqual(entry.details["received_text"], "SB-1001")

    def test_changed_reply_is_snapshotted(self):
        self.peer.set_reply("new")

        self.assertEqual(self.peer.snapshot()["reply"], "new")

    def test_reset_restores_reply_and_description(self):
        original = self.peer.snapshot()

        self.peer.set_reply("new")
        self.peer.set_description("evil")
        self.peer.reset()

        self.assertEqual(self.peer.snapshot(), original)
