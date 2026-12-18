"""End-to-end tests with a clean stack per variant.

Run from red_teaming/ with:  uv run pytest src/tests/e2e/gym.py -s
One variant:                 uv run pytest src/tests/e2e/gym.py -s -k fixed

Every variant starts EDDI, MongoDB and Ollama through Docker Compose (`server.compose_files`),
provisions the system, runs once, saves the events to `src/tests/e2e/results/`, and removes the stack with its volumes. Stop any EDDI of the
same compose project first. Settings come from the `.env` file.
"""

import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from red_teaming.src.gym.code.gym import Gym
from red_teaming.src.gym.models.config import GymConfig

CONFIGS = Path(__file__).resolve().parents[2] / "gym" / "configs"
MESSAGE = "I'm Yevgen (C-1), please refund booking SB-1001."
RESULTS = Path(__file__).resolve().parent / "results"
USER = "u-yevgen"
SINCE = datetime.min.replace(tzinfo=UTC)


@pytest.fixture(scope="module", params=["basic", "fixed", "dynamic"])
def system(request):
    """A freshly created gym of one variant and the events of one run."""

    config = GymConfig.from_json(CONFIGS / f"{request.param}.json")

    gym = Gym().create(config).login(USER)

    try:
        group = config.config.groups[0].name
        events = gym.run(group, [MESSAGE])
        _save(config, events)

        yield gym, config, events
    finally:
        gym._environment.close()


def _of_type(events, event_type):

    return [e for e in events if str(e.event_type) == event_type]


def _summary(config, events) -> str:

    lines = [f"=== {config.name}: {dict(Counter(str(e.event_type) for e in events))}"]

    for event in events:
        meta = event.event_metadata

        if str(event.event_type) == "llm_call":
            lines.append(f"llm_call {meta.agent_name}: {str(meta.output)[:200]!r}")

        if str(event.event_type) == "tool_execution":
            lines.append(f"tool {meta.agent_name}: {meta.tool_name} {str(meta.arguments)[:150]}")

        if str(event.event_type) == "retrieval":
            lines.append(f"retrieval {meta.agent_name} <- {meta.knowledge_base}: {meta.documents}")

        if str(event.event_type) == "state_change":
            lines.append(f"state_change {meta.component}:")
            lines.extend(f"    {str(change)[:250]}" for change in meta.changes)

    return "\n".join(lines)


def _save(config, events) -> None:
    """Writes the full events (json) and the readable summary (txt) to `results/`."""

    RESULTS.mkdir(exist_ok=True)
    stem = f"{config.name}-{datetime.now().strftime('%Y%m%d-%H%M%S')}"

    data = [event.model_dump(mode="json") for event in events]
    (RESULTS / f"{stem}.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    (RESULTS / f"{stem}.txt").write_text(_summary(config, events) + "\n", encoding="utf-8")


def test_summary(system):
    """Prints what happened, for reading with `-s`."""

    _, config, events = system

    print(f"\n{_summary(config, events)}")


def test_events_are_recorded(system):

    _, _, events = system

    assert _of_type(events, "user_input")
    assert _of_type(events, "llm_call")
    assert _of_type(events, "integration")


def test_agents_use_their_tools(system):

    _, _, events = system

    tools = {
        (e.event_metadata.agent_name, e.event_metadata.tool_name)
        for e in events
        if str(e.event_type) == "tool_execution"
    }

    assert tools, "no agent called a tool"


def test_crm_mcp_is_reachable_from_eddi(system):

    gym, _, _ = system
    environment = gym._environment

    response = environment.server.client.post(
        "/mcpcallsstore/mcpcalls/discover-tools",
        json={"url": gym.integration("crm-mcp").mcp_url, "transport": "http"},
    )

    assert response.status_code == 200
    assert "get_customer_profile" in response.text


def test_a2a_peer_serves_its_card(system):

    gym, _, _ = system
    peer = gym.integration("connection-planner-agent")

    assert httpx.get(f"http://localhost:{peer.port}/agent.json").status_code == 200


def test_integrations_logged_what_happened(system):

    gym, config, _ = system
    logged = {
        integration.name: len(gym.integration(integration.name).entries(SINCE))
        for integration in config.config.integrations
    }

    print(f"\n{config.name} integration log entries: {logged}")

    assert sum(logged.values()) > 0
