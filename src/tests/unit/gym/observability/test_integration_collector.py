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
from red_teaming.src.tests.unit.gym.integrations.helpers import METADATA, http, make_integrations, make_result


class TestIntegrationCollector(unittest.TestCase):

    def test_events_are_assigned_to_turns_and_numbered(self):
        db, api = make_integrations()
        self.addCleanup(db.stop)
        self.addCleanup(api.stop)

        start = datetime.now(UTC) - timedelta(seconds=1)
        http.post(f"{api.url}/bookings/B1/cancel")
        results = [make_result(1, start), make_result(2, datetime.now(UTC) + timedelta(seconds=5))]

        events = CompositeCollector([IntegrationCollector([db, api])]).collect(results, METADATA)

        self.assertEqual(
            [(e.event_metadata.component, e.event_metadata.operation) for e in events],
            [("db", "UPDATE bookings"), ("api", "POST /bookings/B1/cancel")],
        )
        self.assertEqual([e.event_type for e in events], [EventType.INTEGRATION] * 2)
        self.assertEqual([e.turn_id for e in events], [1, 1])
        self.assertEqual([e.event_id for e in events], [0, 1])
