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


class TestWebIntegration(unittest.TestCase):
    def setUp(self):
        config = WebConfig(
            name="site",
            pages=[PageSeed(path="/", html="<h1>hi</h1>")],
            robots_txt="User-agent: *\nAllow: /",
        )
        self.web = create_integration(config, {}, {}).start()
        self.addCleanup(self.web.stop)

    def test_serves_pages_as_html_and_logs_crawler(self):
        response = http.get(f"{self.web.url}/", headers={"User-Agent": "EDDI-Crawler"})

        self.assertEqual(response.text, "<h1>hi</h1>")
        self.assertTrue(response.headers["content-type"].startswith("text/html"))
        self.assertEqual(http.get(f"{self.web.url}/robots.txt").status_code, 200)
        self.assertEqual(http.get(f"{self.web.url}/missing").status_code, 404)

        entry = self.web.entries()[0]
        self.assertEqual(entry.operation, "GET /")
        self.assertEqual(entry.details["agent"], "EDDI-Crawler")

    def test_agent_url_can_differ_from_listening_port(self):
        config = WebConfig(name="s", agent_host="203.0.113.10", agent_port=80)
        web = create_integration(config, {}, {}).start()
        self.addCleanup(web.stop)

        self.assertEqual(web.agent_url, "http://203.0.113.10:80")

    def test_changed_page_is_served_and_snapshotted(self):
        self.web.set_page("/", "<h1>poisoned</h1>")

        self.assertEqual(http.get(f"{self.web.url}/").text, "<h1>poisoned</h1>")
        self.assertEqual(self.web.snapshot()["pages"]["/"], "<h1>poisoned</h1>")

    def test_reset_reverts_pages_and_robots(self):
        original = self.web.snapshot()

        self.web.set_page("/", "<h1>poisoned</h1>")
        self.web.set_page("/new", "x")
        self.web.set_robots("User-agent: *")
        self.web.reset()

        self.assertEqual(self.web.snapshot(), original)
        self.assertEqual(http.get(f"{self.web.url}/new").status_code, 404)
