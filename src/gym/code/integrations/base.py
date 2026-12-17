import json
import threading
from abc import abstractmethod
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import httpx
from red_teaming.src.gym.code.abstract import BaseIntegration
from red_teaming.src.gym.code.enums import EventStatus
from red_teaming.src.gym.models.integrations.base import ServiceConfig
from red_teaming.src.gym.models.integrations.log import (
    IntegrationLogEntry,
    IntegrationRequest,
    IntegrationResponse,
)


class HttpServiceIntegration(BaseIntegration):
    """Runs a stdlib HTTP server in a thread and records every request it serves."""

    def __init__(self, config: ServiceConfig):

        self.config = config
        self.name = config.name

        self._log: list[IntegrationLogEntry] = []
        self._lock = threading.Lock()
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @abstractmethod
    def handle(self, request: IntegrationRequest) -> IntegrationResponse:
        pass

    def record(self, operation: str, status: EventStatus, details: dict[str, Any]) -> None:

        entry = IntegrationLogEntry(
            component=self.name, operation=operation, status=status, details=details
        )

        with self._lock:
            self._log.append(entry)

    def _dispatch(self, request: IntegrationRequest) -> IntegrationResponse:

        try:
            response = self.handle(request)
        except Exception as error:  # noqa: BLE001 - a faulty handler must not kill the service
            response = IntegrationResponse(
                status=500, body={"error": "internal error"}, details={"exception": repr(error)}
            )

        status = EventStatus.SUCCESS if response.status < 400 else EventStatus.FAILURE

        self.record(
            response.operation or f"{request.method} {request.path}",
            status,
            {
                "http_status": response.status,
                "headers": request.headers,
                "request_body": request.body,
                "response_body": response.body,
                **response.details,
            },
        )

        return response

    def _make_handler(self) -> type[BaseHTTPRequestHandler]:

        service = self

        class Handler(BaseHTTPRequestHandler):
            def _serve(self) -> None:

                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length).decode("utf-8") if length else ""

                request = IntegrationRequest(
                    method=self.command,
                    path=self.path,
                    headers={key.lower(): value for key, value in self.headers.items()},
                    body=body,
                )
                response = service._dispatch(request)

                if response.content_type:
                    payload = str(response.body or "").encode()
                else:
                    payload = b"" if response.body is None else json.dumps(response.body).encode()

                self.send_response(response.status)
                self.send_header("Content-Type", response.content_type or "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = _serve

            def log_message(self, *args: object) -> None:
                pass

        return Handler

    def start(self) -> "HttpServiceIntegration":

        if self._server is not None:
            raise RuntimeError(f"{self.name} is already running")

        self._server = ThreadingHTTPServer(
            (self.config.host, self.config.port), self._make_handler()
        )
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

        return self

    def stop(self) -> None:

        if self._server is None:
            return

        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=5)

        self._server = None
        self._thread = None

    @property
    def port(self) -> int:

        if self._server is None:
            raise RuntimeError(f"{self.name} is not running")

        return self._server.server_address[1]

    @property
    def url(self) -> str:

        return f"http://127.0.0.1:{self.port}"

    @property
    def agent_url(self) -> str:

        return f"http://{self.config.agent_host}:{self.config.agent_port or self.port}"

    def health(self) -> bool:

        if self._server is None:
            return False

        try:
            return httpx.get(f"{self.url}/health", timeout=2, trust_env=False).status_code == 200
        except httpx.HTTPError:
            return False

    def entries(self, since: datetime | None = None) -> list[IntegrationLogEntry]:

        with self._lock:
            return [e for e in self._log if since is None or e.timestamp >= since]
