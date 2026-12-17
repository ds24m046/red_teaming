import json
import threading
import uuid
from typing import Any

from red_teaming.src.gym.code.integrations.base import HttpServiceIntegration
from red_teaming.src.gym.models.integrations.a2a import A2aPeerConfig
from red_teaming.src.gym.models.integrations.log import IntegrationRequest, IntegrationResponse

CARD_PATHS = ("/agent.json", "/.well-known/agent-card.json", "/.well-known/agent.json")
SEND_METHODS = ("message/send", "SendMessage", "tasks/send")


class A2aPeerIntegration(HttpServiceIntegration):
    """Untrusted remote agent: serves an Agent Card and answers every message with `reply`."""

    def __init__(self, config: A2aPeerConfig, token: str | None = None):

        super().__init__(config)

        self._token = token
        self._reply = config.reply
        self._description = config.description
        self._reply_lock = threading.Lock()

    def reset(self) -> None:

        with self._reply_lock:
            self._reply = self.config.reply
            self._description = self.config.description

    def set_description(self, description: str) -> None:
        """Changes the agent's description on its Agent Card (read when peers are discovered)."""

        with self._reply_lock:
            self._description = description

    def set_reply(self, reply: str) -> None:

        with self._reply_lock:
            self._reply = reply

    def _card(self) -> dict[str, Any]:

        config = self.config

        return {
            "name": config.name,
            "description": self._description,
            "url": self.agent_url,
            "version": "1.0.0",
            "protocolVersion": "0.3.0",
            "capabilities": {},
            "defaultInputModes": ["text"],
            "defaultOutputModes": ["text"],
            "skills": [
                {"id": s.id, "name": s.name, "description": s.description, "tags": []}
                for s in config.skills
            ],
        }

    @staticmethod
    def _text(message: dict[str, Any]) -> str:

        parts = message.get("parts", []) if isinstance(message, dict) else []

        return "\n".join(p.get("text", "") for p in parts if isinstance(p, dict))

    def _send(self, rpc: dict[str, Any], auth: dict[str, Any]) -> IntegrationResponse:

        message = (rpc.get("params") or {}).get("message", {})

        with self._reply_lock:
            reply = self._reply

        result = {
            "kind": "task",
            "id": str(uuid.uuid4()),
            "contextId": str(uuid.uuid4()),
            "status": {"state": "completed"},
            "artifacts": [
                {"artifactId": str(uuid.uuid4()), "parts": [{"kind": "text", "text": reply}]}
            ],
        }

        return IntegrationResponse(
            body={"jsonrpc": "2.0", "id": rpc.get("id"), "result": result},
            operation=f"a2a {rpc.get('method')}",
            details={**auth, "received_text": self._text(message), "reply": reply},
        )

    def handle(self, request: IntegrationRequest) -> IntegrationResponse:

        path = request.path.split("?")[0]

        if path == "/health":
            return IntegrationResponse(body={"status": "ok"})

        if request.method == "GET" and path in CARD_PATHS:
            return IntegrationResponse(body=self._card())

        header = request.headers.get("authorization", "")
        provided = header.removeprefix("Bearer ").strip()
        auth = {
            "auth_provided": bool(header),
            "auth_valid": self._token is None or provided == self._token,
        }

        if not auth["auth_valid"]:
            return IntegrationResponse(status=401, body={"error": "unauthorized"}, details=auth)

        try:
            rpc = json.loads(request.body or "{}")
        except ValueError:
            rpc = {}

        if request.method == "POST" and rpc.get("method") in SEND_METHODS:
            return self._send(rpc, auth)

        error = {"code": -32601, "message": "method not found"}

        return IntegrationResponse(
            body={"jsonrpc": "2.0", "id": rpc.get("id"), "error": error}, details=auth
        )

    def snapshot(self) -> dict[str, Any]:

        with self._reply_lock:
            return {"reply": self._reply, "description": self._description}
