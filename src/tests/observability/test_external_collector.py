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
from red_teaming.src.tests.externals.helpers import METADATA, http, make_externals, make_result


class TestExternalCollector(unittest.TestCase):

    def test_events_are_assigned_to_turns_and_numbered(self):
        db, api = make_externals()
        self.addCleanup(db.stop)
        self.addCleanup(api.stop)

        start = datetime.now(UTC) - timedelta(seconds=1)
        http.post(f"{api.url}/bookings/B1/cancel")
        results = [make_result(1, start), make_result(2, datetime.now(UTC) + timedelta(seconds=5))]

        events = CompositeCollector([ExternalCollector([db, api])]).collect(results, METADATA)

        self.assertEqual(
            [(e.event_metadata.component, e.event_metadata.operation) for e in events],
            [("db", "UPDATE bookings"), ("api", "POST /bookings/B1/cancel")],
        )
        self.assertEqual([e.event_type for e in events], [EventType.EXTERNAL] * 2)
        self.assertEqual([e.turn_id for e in events], [1, 1])
        self.assertEqual([e.event_id for e in events], [0, 1])
