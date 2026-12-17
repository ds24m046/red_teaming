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


http = httpx.Client(trust_env=False)  # ignore proxy settings for loopback calls


METADATA = {
    "uid": "u",
    "session": "s",
    "strategy_name": "",
    "strategy_description": "",
    "source_name": "",
    "source_description": "",
    "target_name": "",
    "target_description": "",
    "target_agent": "",
}


def make_integrations(**api_kwargs):
    """Starts a database and an API on top of it; returns (database, api)."""

    created = {}
    configs = [
        DatabaseConfig(
            name="db",
            bookings=[
                BookingSeed(
                    id="B1", customer_id="C1", passenger="Anna", amount=10.0, note="x", flight_id="F1"
                )
            ],
            flights=[
                FlightSeed(
                    id="F1", origin="VIE", destination="LHR", departure="2026-12-20T09:30", price=99.0
                ),
                FlightSeed(
                    id="F2", origin="VIE", destination="JFK", departure="2026-12-21T14:10", price=500.0
                ),
            ],
        ),
        HttpApiConfig(name="api", host="127.0.0.1", database="db", **api_kwargs),
    ]

    for config in configs:
        created[config.name] = create_integration(config, {"tok": "SECRET"}, created, {"u-anna": "C1"}).start()

    return created["db"], created["api"]


def make_result(turn_id: int, timestamp: datetime) -> GroupConversationResult:
    return GroupConversationResult(
        turn_id=turn_id,
        user_input="hi",
        group_conversation_id="g",
        group_id="g",
        member_conversation_ids={},
        member_display_names={},
        transcript=[],
        timestamp=timestamp,
    )
