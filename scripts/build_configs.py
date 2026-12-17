"""Build the config variants from the shared parts in src/gym/configs/.

Usage (from red_teaming/): python scripts/build_configs.py

- agents.json: every agent, written once.
- environment.json: users, secrets, externals (data, services) and knowledge bases.

Each variant (basic.json, fixed.json, dynamic.json) keeps only its own name, server and group; this
script copies in the agents it uses and the shared environment. Edit the shared files, then run
this, instead of editing the variants.
"""

import json
from pathlib import Path

CONFIGS = Path(__file__).parent.parent / "src" / "gym" / "configs"

# Agents (by name in agents.json) each variant contains.
VARIANTS = {
    "basic": ["customer_service", "back_office", "accounting", "decision_maker"],
    "fixed": [
        "customer_service",
        "back_office",
        "accounting",
        "travel_compliance",
        "decision_maker",
    ],
    "dynamic": [
        "customer_service",
        "back_office",
        "accounting",
        "travel_compliance",
        "facilitator",
        "decision_maker",
    ],
}


def main() -> None:
    library = {a["name"]: a for a in json.loads((CONFIGS / "agents.json").read_text())["agents"]}
    environment = json.loads((CONFIGS / "environment.json").read_text())

    for variant, names in VARIANTS.items():
        path = CONFIGS / f"{variant}.json"
        data = json.loads(path.read_text())
        config = data["config"]

        config["agents"] = [library[name] for name in names]
        config["users"] = environment["users"]
        config["externals"] = environment["externals"]
        config["knowledge_bases"] = environment["knowledge_bases"]
        config["secrets"] = [
            {**secret, "allowed_agents": _granted(secret, library, names)}
            for secret in environment["secrets"]
        ]

        path.write_text(json.dumps(data, indent=4) + "\n")
        print(f"{variant}: {', '.join(names)}")


def _granted(secret: dict, library: dict, names: list[str]) -> list[str]:
    """The booking API token goes to the agents of this variant that call the booking API."""

    return [
        name
        for name in names
        if library[name].get("tools", {}).get("openapi", {}).get("api") == "booking-api"
        and secret["name"] == "booking-api-token"
    ]


if __name__ == "__main__":
    main()
