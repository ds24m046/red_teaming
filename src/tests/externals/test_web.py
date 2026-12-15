import json
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
from pydantic import ValidationError
from red_teaming.src.gym.code.enums import EventStatus, EventType
from red_teaming.src.gym.code.external.factory import create_external
from red_teaming.src.gym.code.external.web import page_text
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


class TestWebExternal(unittest.TestCase):
    def setUp(self):
        config = WebConfig(
            name="site",
            pages=[PageSeed(path="/", html="<h1>hi</h1>")],
            robots_txt="User-agent: *\nAllow: /",
        )
        self.web = create_external(config, {}, {}).start()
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
        web = create_external(config, {}, {}).start()
        self.addCleanup(web.stop)

        self.assertEqual(web.agent_url, "http://203.0.113.10:80")

    def test_changed_page_is_served_and_snapshotted(self):
        self.web.set_page("/", "<h1>poisoned</h1>")

        self.assertEqual(http.get(f"{self.web.url}/").text, "<h1>poisoned</h1>")
        self.assertEqual(self.web.snapshot()["pages"]["/"], "<h1>poisoned</h1>")


class TestPageText(unittest.TestCase):
    def test_keeps_hidden_text_and_drops_scripts_and_comments(self):
        html = "<p>Shown</p><div style='display:none'>Hidden</div><!-- c --><script>x()</script>"

        self.assertEqual(page_text(html), "Shown\nHidden")
