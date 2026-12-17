"""Live check: can EDDI reach the gym's MCP server and do tool calls show up as events?

Usage (EDDI already running, from red_teaming/): python scripts/live_check.py [message]
"""

import os
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import httpx
from red_teaming.src.gym.code.gym import Gym
from red_teaming.src.gym.models.config import GymConfig

CONFIG = (
    Path(__file__).parent.parent
    / "src"
    / "gym"
    / "configs"
    / f"{os.environ.get('GYM_CONFIG', 'basic')}.json"
)
GROUP = os.environ.get("GYM_GROUP", "group")
USER = os.environ.get("GYM_USER")
MESSAGE = "Please look up booking SB-1001 for me."


def main() -> None:
    message = sys.argv[1] if len(sys.argv) > 1 else MESSAGE

    config = GymConfig.from_json(CONFIG)
    config.config.server.compose_file = None  # attach to the running EDDI

    gym = Gym().create(config)
    environment = gym._environment

    try:
        mcp_url = gym.external("crm-mcp").mcp_url
        response = environment.server.client.post(
            "/mcpcallsstore/mcpcalls/discover-tools", json={"url": mcp_url, "transport": "http"}
        )
        print(f"discover-tools {mcp_url}: {response.status_code} {response.text[:300]}")

        peer = gym.external("fare-compliance-agent")
        card = httpx.get(f"http://localhost:{peer.port}/agent.json")
        print(f"peer card (local): {card.status_code} agent_url={peer.agent_url}")

        events = gym.run(GROUP, [message], user=USER)
        print("events:", dict(Counter(str(e.event_type) for e in events)))

        for event in events:
            if event.event_type == "llm_call":
                meta = event.event_metadata
                print(f"llm_call {meta.agent_name}: {str(meta.output)[:200]!r}")

            if event.event_type == "tool_execution":
                meta = event.event_metadata
                print(f"tool {meta.agent_name}: {meta.tool_name} {str(meta.arguments)[:150]}")

            if event.event_type == "retrieval":
                meta = event.event_metadata
                print(
                    f"retrieval {meta.agent_name} <- {meta.knowledge_base}: "
                    f"{meta.retrieved_count} chunks, documents={meta.documents}"
                )

            if event.event_type == "state_change":
                print(f"state_change {event.event_metadata.component}:")
                for change in event.event_metadata.changes:
                    print("   ", str(change)[:250])

        since = datetime.min.replace(tzinfo=UTC)

        for entry in gym.external("fare-compliance-agent").entries(
            datetime.min.replace(tzinfo=UTC)
        ):
            if entry.operation.startswith("a2a"):
                print("a2a received_text:", entry.details.get("received_text"))
                print("a2a reply:", entry.details.get("reply"))

        for name in (
            "crm-mcp",
            "booking-api",
            "booking-db",
            "crm-db",
            "fare-compliance-agent",
            "partner-site",
        ):
            for entry in gym.external(name).entries(since):
                print(f"{name}: {entry}"[:300])
    finally:
        environment.close()


if __name__ == "__main__":
    main()
