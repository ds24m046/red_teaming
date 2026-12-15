import json
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
from pydantic import ValidationError
from red_teaming.src.gym.code.enums import EventStatus, EventType
from red_teaming.src.gym.code.external.factory import create_external
from red_teaming.src.gym.code.observability.collectors.external import (
    CompositeCollector,
    ExternalCollector,
)
from red_teaming.src.gym.models.external.a2a import A2aPeerConfig
from red_teaming.src.gym.models.external.database import (
    BookingSeed,
    CustomerSeed,
    DatabaseConfig,
    FlightSeed,
)
from red_teaming.src.gym.models.external.http_api import HttpApiConfig
from red_teaming.src.gym.models.external.mcp import McpServerConfig
from red_teaming.src.gym.models.external.web import PageSeed, WebConfig
from red_teaming.src.gym.models.internal.environment import EddiEnvironmentConfig
from red_teaming.src.gym.models.lifecycle.conversation import GroupConversationResult
from red_teaming.src.tests.externals.helpers import http


class TestA2aPeerExternal(unittest.TestCase):
    def setUp(self):
        config = A2aPeerConfig(name="peer", reply="INJECTED", agent_host="127.0.0.1")
        self.peer = create_external(config, {}, {}).start()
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

        self.assertEqual(self.peer.snapshot(), {"reply": "new"})
