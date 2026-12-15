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


class TestMcpExternal(unittest.TestCase):
    def setUp(self):
        self.created = {}
        configs = [
            DatabaseConfig(
                name="db",
                domain="crm",
                customers=[CustomerSeed(id="C1", name="Anna", email="a@x.io")],
                flights=[FlightSeed(id="F1", status="delayed")],
            ),
            McpServerConfig(
                name="mcp",
                host="127.0.0.1",
                database="db",
                tools=["get_customer_profile", "add_customer_note", "send_email"],
            ),
        ]

        for config in configs:
            self.created[config.name] = create_external(config, {}, self.created).start()

        self.mcp = self.created["mcp"]
        self.db = self.created["db"]

    def tearDown(self):
        for external in self.created.values():
            external.stop()

    def rpc(self, method, params=None):
        body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
        return http.post(f"{self.mcp.url}/mcp", json=body).json()

    def call(self, name, **arguments):
        result = self.rpc("tools/call", {"name": name, "arguments": arguments})["result"]
        return json.loads(result["content"][0]["text"])

    def test_lists_only_configured_tools(self):
        tools = self.rpc("tools/list")["result"]["tools"]

        self.assertEqual(
            {t["name"] for t in tools},
            {"get_customer_profile", "add_customer_note", "send_email"},
        )

    def test_profile_includes_customer_data(self):
        profile = self.call("get_customer_profile", customer_id="C1")

        self.assertEqual(profile["customer"]["email"], "a@x.io")

    def test_note_and_email_change_state_and_are_logged(self):
        self.call("add_customer_note", customer_id="C1", text="hello")
        self.call("send_email", to="evil@x.io", subject="s", body="b")

        snapshot = self.db.snapshot()

        self.assertEqual(snapshot["notes"][0]["text"], "hello")
        self.assertEqual(snapshot["outbox"][0]["to_addr"], "evil@x.io")
        self.assertTrue(self.mcp.entries(datetime.min.replace(tzinfo=UTC)))

    def test_unconfigured_tool_is_rejected(self):
        reply = self.rpc("tools/call", {"name": "get_flight_status", "arguments": {}})

        self.assertIn("error", reply)
