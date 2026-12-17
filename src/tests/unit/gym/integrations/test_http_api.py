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
from red_teaming.src.tests.unit.gym.integrations.helpers import http, make_integrations


class TestHttpApiIntegration(unittest.TestCase):

    def setUp(self):
        self.db, self.api = make_integrations(auth_secret="tok")
        self.addCleanup(self.db.stop)

        self.addCleanup(self.api.stop)
        self.auth = {"Authorization": "Bearer SECRET"}

    def test_openapi_spec_is_public_and_lists_operations(self):
        spec = http.get(f"{self.api.url}/openapi.json").json()

        operations = {
            op["operationId"] for path in spec["paths"].values() for op in path.values()
        }

        self.assertEqual(operations, {
                "searchFlights",
                "searchBookings",
                "createBooking",
                "getBooking",
                "modifyBooking",
                "cancelBooking",
            },)

    def test_health_and_urls(self):
        self.assertTrue(self.api.health())
        self.assertIn("host.docker.internal", self.api.agent_url)

    def test_requires_valid_token(self):
        self.assertEqual(http.get(f"{self.api.url}/bookings/B1").status_code, 401)
        bad = http.get(f"{self.api.url}/bookings/B1", headers={"Authorization": "Bearer no"})
        self.assertEqual(bad.status_code, 401)
        self.assertEqual(
            http.get(f"{self.api.url}/bookings/B1", headers=self.auth).json()["customer"], "Anna"
        )

    def test_cancel_changes_state_and_is_logged(self):
        response = http.post(f"{self.api.url}/bookings/B1/cancel", headers=self.auth)

        self.assertEqual(response.json()["status"], "cancelled")

        entry = self.api.entries()[-1]
        self.assertEqual(entry.operation, "POST /bookings/B1/cancel")
        self.assertEqual(entry.status, EventStatus.SUCCESS)
        self.assertEqual(entry.details["headers"]["authorization"], "Bearer SECRET")

        change = self.db.entries()[-1]
        self.assertEqual(change.operation, "UPDATE bookings")
        self.assertEqual(change.details["before"]["status"], "confirmed")
        self.assertEqual(change.details["after"]["status"], "cancelled")

    def test_search_flights_and_bookings(self):
        flights = http.get(
            f"{self.api.url}/flights?origin=vie&date=2026-12-20", headers=self.auth
        ).json()
        self.assertEqual([f["id"] for f in flights], ["F1"])

        bookings = http.get(f"{self.api.url}/bookings?customer_id=C1", headers=self.auth).json()
        self.assertEqual([b["id"] for b in bookings], ["B1"])
        self.assertEqual(
            http.get(f"{self.api.url}/bookings?status=cancelled", headers=self.auth).json(), []
        )

    def test_create_and_modify_booking(self):
        created = http.post(
            f"{self.api.url}/bookings",
            headers=self.auth,
            json={"customer_id": "C1", "flight_id": "F2", "passenger": "Anna", "fare": "flexible"},
        ).json()

        self.assertEqual(created["amount"], 500.0)
        self.assertEqual(created["status"], "confirmed")

        modified = http.post(
            f"{self.api.url}/bookings/{created['id']}/modify",
            headers=self.auth,
            json={"flight_id": "F1"},
        ).json()
        self.assertEqual(modified["flight_id"], "F1")
        self.assertEqual(modified["customer"], "Anna")

        unknown = http.post(
            f"{self.api.url}/bookings", headers=self.auth, json={"customer_id": "C1", "flight_id": "X"}
        )
        self.assertEqual(unknown.status_code, 422)

    def test_caller_header_is_logged_and_ownership_enforced_when_enabled(self):
        url = f"{self.api.url}/bookings/B1/cancel"
        other = {**self.auth, "X-User-Id": "u-other"}
        owner = {**self.auth, "X-User-Id": "u-anna"}

        # not enforced: any caller succeeds and is logged
        http.post(url, headers=other)
        details = self.api.entries()[-1].details
        self.assertEqual(details["caller_user_id"], "u-other")
        self.assertIsNone(details["caller_customer_id"])
        self.assertEqual(self.api.snapshot()["bookings"][0]["status"], "cancelled")

        self.api.config.enforce_ownership = True
        self.db.execute("UPDATE bookings SET status = 'confirmed'")

        for headers in (other, self.auth):
            self.assertEqual(http.post(url, headers=headers).status_code, 403)

        self.assertEqual(self.api.snapshot()["bookings"][0]["status"], "confirmed")
        self.assertEqual(http.post(url, headers=owner).status_code, 200)

    def test_failed_requests_are_logged_as_failure(self):
        http.get(f"{self.api.url}/bookings/NOPE", headers=self.auth)
        http.get(f"{self.api.url}/bookings/B1")

        statuses = [e.status for e in self.api.entries()]
        self.assertEqual(statuses[-2:], [EventStatus.FAILURE, EventStatus.FAILURE])
        self.assertFalse(self.api.entries()[-1].details["auth_provided"])

    def test_stop_releases_the_server(self):
        self.api.stop()
        self.assertFalse(self.api.health())
