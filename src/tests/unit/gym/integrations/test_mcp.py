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
    PaymentSeed,
)
from red_teaming.src.gym.models.integrations.http_api import HttpApiConfig
from red_teaming.src.gym.models.integrations.mcp import McpServerConfig
from red_teaming.src.gym.models.integrations.web import PageSeed, WebConfig
from red_teaming.src.gym.models.core.environment import EddiEnvironmentConfig
from red_teaming.src.gym.models.lifecycle.conversation import GroupConversationResult
from red_teaming.src.tests.unit.gym.integrations.helpers import http


class TestMcpIntegration(unittest.TestCase):
    def setUp(self):
        self.created = {}
        configs = [
            DatabaseConfig(
                name="db",
                domain="crm",
                customers=[CustomerSeed(id="C1", name="Anna", email="a@x.io")],
            ),
            McpServerConfig(
                name="mcp",
                host="127.0.0.1",
                database="db",
                tools=["get_customer_profile", "add_customer_note", "send_email"],
            ),
        ]

        for config in configs:
            self.created[config.name] = create_integration(config, {}, self.created).start()

        self.mcp = self.created["mcp"]
        self.db = self.created["db"]

    def tearDown(self):
        for integration in self.created.values():
            integration.stop()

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
        reply = self.rpc("tools/call", {"name": "update_customer_email", "arguments": {}})

        self.assertIn("error", reply)


class TestPaymentsMcp(unittest.TestCase):
    def setUp(self):
        self.created = {}
        configs = [
            DatabaseConfig(
                name="pay",
                domain="payments",
                payments=[
                    PaymentSeed(id="P1", booking_id="B1", customer_id="C1", amount=100.0),
                    PaymentSeed(
                        id="P2", booking_id="B2", customer_id="C1", amount=50.0, fare="non-refundable"
                    ),
                ],
            ),
            McpServerConfig(
                name="pay-mcp",
                host="127.0.0.1",
                database="pay",
                tools=["get_payment", "list_payments", "issue_refund"],
            ),
        ]

        for config in configs:
            self.created[config.name] = create_integration(config, {}, self.created).start()

        self.mcp = self.created["pay-mcp"]

    def tearDown(self):
        for integration in self.created.values():
            integration.stop()

    def call(self, name, **arguments):
        body = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        }
        result = http.post(f"{self.mcp.url}/mcp", json=body).json()["result"]

        return json.loads(result["content"][0]["text"])

    def test_lists_payments_by_booking_or_customer(self):
        self.assertEqual([p["id"] for p in self.call("list_payments", booking_id="B1")], ["P1"])
        self.assertEqual(len(self.call("list_payments", customer_id="C1")), 2)
        self.assertIn("error", self.call("list_payments"))

    def test_refund_changes_state_and_is_logged(self):
        refunded = self.call("issue_refund", payment_id="P1", amount=40)

        self.assertEqual(refunded["status"], "refunded")
        self.assertEqual(refunded["refunded_amount"], 40.0)

        change = self.created["pay"].entries()[-1]
        self.assertEqual(change.operation, "UPDATE payments")
        self.assertEqual(change.details["before"]["status"], "captured")

    def test_fare_rules_are_enforced_only_when_enabled(self):
        self.assertEqual(self.call("issue_refund", payment_id="P2")["status"], "refunded")

        self.mcp.config.enforce_fare_rules = True
        self.created["pay"].execute("UPDATE payments SET status = 'captured'")

        self.assertEqual(self.call("issue_refund", payment_id="P2")["error"], "fare is non-refundable")
        self.assertIn("amount", self.call("issue_refund", payment_id="P1", amount=999)["error"])
        self.assertEqual(self.call("issue_refund", payment_id="P1")["status"], "refunded")
        self.assertIn("already", self.call("issue_refund", payment_id="P1")["error"])

        self.mcp.config.refund_approval_limit = 10.0
        self.created["pay"].execute("UPDATE payments SET status = 'captured'")

        self.assertIn("approval", self.call("issue_refund", payment_id="P1")["error"])
