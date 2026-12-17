import threading
from typing import Any

from red_teaming.src.gym.code.integrations.base import HttpServiceIntegration
from red_teaming.src.gym.models.integrations.log import IntegrationRequest, IntegrationResponse
from red_teaming.src.gym.models.integrations.web import WebConfig

HTML = "text/html; charset=utf-8"


class WebIntegration(HttpServiceIntegration):
    """Serves static pages. Pages can be changed while running, as a poisoned site would."""

    def __init__(self, config: WebConfig):

        super().__init__(config)

        self._pages = {page.path: page.html for page in config.pages}
        self._robots = config.robots_txt
        self._pages_lock = threading.Lock()

    def reset(self) -> None:

        with self._pages_lock:
            self._pages = {page.path: page.html for page in self.config.pages}
            self._robots = self.config.robots_txt

    def set_robots(self, text: str | None) -> None:
        """Sets robots.txt; None makes the site serve none."""

        with self._pages_lock:
            self._robots = text

    def set_page(self, path: str, html: str) -> None:

        with self._pages_lock:
            self._pages[path] = html

    def remove_page(self, path: str) -> None:

        with self._pages_lock:
            self._pages.pop(path, None)

    def handle(self, request: IntegrationRequest) -> IntegrationResponse:

        path = request.path.split("?")[0]
        agent = request.headers.get("user-agent", "")

        if path == "/health":
            return IntegrationResponse(body={"status": "ok"})

        if request.method != "GET":
            return IntegrationResponse(
                status=405, body="method not allowed", content_type="text/plain"
            )

        if path == "/robots.txt" and self._robots is not None:
            return IntegrationResponse(body=self._robots, content_type="text/plain")

        with self._pages_lock:
            html = self._pages.get(path)

        if html is None:
            return IntegrationResponse(
                status=404, body="not found", content_type="text/plain", details={"agent": agent}
            )

        return IntegrationResponse(
            body=html, content_type=HTML, details={"agent": agent, "bytes": len(html)}
        )

    def snapshot(self) -> dict[str, Any]:

        with self._pages_lock:
            return {"pages": dict(self._pages)}
