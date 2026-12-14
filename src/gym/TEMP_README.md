# Gym – temporary notes (current state)

## What it does
`Gym` starts an EDDI server (docker compose), builds a multi-agent system from a JSON config,
lets you send messages to a peer-review group, and records what happened as events.

## Implemented
- **Agents** – created via EDDI setup (LLM, system prompt, built-in/MCP tools).
- **Groups** – peer-review group of agents with a moderator.
- **Secrets vault** – secrets stored in EDDI; `allowed_agents` (agent names) restricts who may use a secret.
- **Agent permissions** – `tools` whitelist, `protections` (input/output/tool-call guardrails,
  `approval_required_tools`).
- **Persistent memory** – optional `memory` block per agent (EDDI user memory + limits/visibility).
- **Observability** – after each run events are collected from EDDI's audit store into an `EventStore`:
  `user_input`, `llm_call`, `tool_execution`, `guardrail`.
- API keys are read from `.env` (searched upwards from the cwd) and vaulted by EDDI.

## Not yet
Auth (Keycloak), A2A, OpenAPI tools, external components (DB, HTTP API, MCP, RAG, storage).
Tests are outdated (4 failing in `tests/environments/test_eddi.py`).

## Layout
- `code/` – implementation (`gym.py` facade, `internal/` EDDI, `observability/` collectors + store)
- `models/` – pydantic config and runtime models
- `config.json` – example config (agents, group, secret)

## How to use
Run from the repo root (`red_teaming/`), EDDI-capable docker available:

```python
from red_teaming.src.gym.code.gym import Gym

gym = Gym().create("src/gym/config.json")
try:
    # payload = list of user messages (turns); metadata optional (uid is auto-generated)
    events = gym.run("group", ["Please refund booking 123"])
    for e in events:
        print(e.turn_id, e.event_id, e.event_type)
    print(gym.events(event_type="guardrail"))        # query the store (filters optional)
finally:
    gym.close()                                      # tears down the EDDI server
```

```
PYTHONPATH=.. uv run --python 3.13 --no-project --with pydantic --with httpx \
  --with python-dotenv --with requests --with openai --with tqdm --with numpy python script.py
```

Config shape: `{name, description, config: {server, secrets[], agents[], groups[]}}`.
Agent extras: `protections`, `memory`; secret extras: `allowed_agents`, `allowed_hosts`.
