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
from red_teaming.src.tests.externals.helpers import make_externals


class TestSqliteExternal(unittest.TestCase):

    def setUp(self):
        self.db, _ = make_externals()
        self.addCleanup(self.db.stop)

    def test_seeding_is_not_audited(self):
        self.assertEqual(self.db.entries(), [])
        self.assertEqual(self.db.snapshot()["customers"][0]["name"], "Anna")

    def test_any_change_is_audited_even_raw_sql(self):
        self.db.execute("INSERT INTO customers (id, name) VALUES ('C2', 'Ben')")
        self.db.execute("DELETE FROM customers WHERE id = 'C2'")

        entries = self.db.entries()

        self.assertEqual([e.operation for e in entries], ["INSERT customers", "DELETE customers"])
        self.assertIsNone(entries[0].details["before"])
        self.assertEqual(entries[1].details["before"]["name"], "Ben")

    def test_entries_respect_since(self):
        self.db.execute("UPDATE bookings SET status = 'x' WHERE id = 'B1'")

        self.assertEqual(self.db.entries(since=datetime.now(UTC) + timedelta(seconds=5)), [])

    def test_stop_removes_temporary_file(self):
        path = self.db.url.removeprefix("sqlite:///")
        self.db.stop()

        self.assertFalse(Path(path).exists())
        self.assertFalse(self.db.health())
