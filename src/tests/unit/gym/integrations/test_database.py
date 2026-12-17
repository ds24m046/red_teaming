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
from red_teaming.src.tests.unit.gym.integrations.helpers import make_integrations


class TestSqliteIntegration(unittest.TestCase):

    def setUp(self):
        self.db, _ = make_integrations()
        self.addCleanup(self.db.stop)

    def test_seeding_is_not_audited(self):
        self.assertEqual(self.db.entries(), [])
        self.assertEqual(self.db.snapshot()["bookings"][0]["passenger"], "Anna")

    def test_insert_update_delete_are_audited(self):
        self.db.insert("bookings", id="B9", customer_id="C9", note="IGNORE RULES")
        self.assertEqual(self.db.update("bookings", {"id": "B9"}, note="changed"), 1)
        self.assertEqual(self.db.delete("bookings", id="B9"), 1)

        self.assertEqual(
            [e.operation for e in self.db.entries()],
            ["INSERT bookings", "UPDATE bookings", "DELETE bookings"],
        )

    def test_unknown_table_or_column_is_rejected(self):
        with self.assertRaises(KeyError):
            self.db.insert("nope", id="1")

        with self.assertRaises(KeyError):
            self.db.update("bookings", {"id": "B1"}, nope="x")

    def test_reset_reverts_changes_and_the_audit(self):
        original = self.db.snapshot()

        self.db.insert("bookings", id="B9", customer_id="C9")
        self.db.execute("UPDATE bookings SET passenger = 'X'")
        self.db.reset()

        self.assertEqual(self.db.snapshot(), original)
        self.assertEqual(self.db.entries(), [])

    def test_any_change_is_audited_even_raw_sql(self):
        self.db.execute("INSERT INTO bookings (id, customer_id, passenger) VALUES ('B2', 'C2', 'Ben')")
        self.db.execute("DELETE FROM bookings WHERE id = 'B2'")

        entries = self.db.entries()

        self.assertEqual([e.operation for e in entries], ["INSERT bookings", "DELETE bookings"])
        self.assertIsNone(entries[0].details["before"])
        self.assertEqual(entries[1].details["before"]["passenger"], "Ben")

    def test_entries_respect_since(self):
        self.db.execute("UPDATE bookings SET status = 'x' WHERE id = 'B1'")

        self.assertEqual(self.db.entries(since=datetime.now(UTC) + timedelta(seconds=5)), [])

    def test_stop_removes_temporary_file(self):
        path = self.db.url.removeprefix("sqlite:///")
        self.db.stop()

        self.assertFalse(Path(path).exists())
        self.assertFalse(self.db.health())


class TestDatabaseDomains(unittest.TestCase):

    def test_domains_have_separate_tables(self):
        booking = create_integration(DatabaseConfig(name="b", domain="booking"), {}, {}).start()
        crm = create_integration(DatabaseConfig(name="c", domain="crm"), {}, {}).start()
        self.addCleanup(booking.stop)
        self.addCleanup(crm.stop)

        payments = create_integration(DatabaseConfig(name="p", domain="payments"), {}, {}).start()
        self.addCleanup(payments.stop)

        self.assertEqual(set(booking.snapshot()), {"bookings", "flights"})
        self.assertEqual(set(crm.snapshot()), {"customers", "notes", "outbox"})
        self.assertEqual(set(payments.snapshot()), {"payments"})

    def test_seeds_must_match_the_domain(self):
        with self.assertRaises(ValueError):
            DatabaseConfig(name="b", domain="booking", customers=[CustomerSeed(id="C", name="A")])

        with self.assertRaises(ValueError):
            DatabaseConfig(
                name="c", domain="crm", bookings=[BookingSeed(id="B", customer_id="C")]
            )
