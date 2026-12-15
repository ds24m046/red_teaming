import threading
from html.parser import HTMLParser
from typing import Any

from red_teaming.src.gym.code.external.base import HttpServiceExternal
from red_teaming.src.gym.models.external.log import ExternalRequest, ExternalResponse
from red_teaming.src.gym.models.external.web import WebConfig

HTML = "text/html; charset=utf-8"


class _TextNodes(HTMLParser):
    def __init__(self):
        super().__init__()
        self.lines: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._skip += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip and data.strip():
            self.lines.append(" ".join(data.split()))


def page_text(html: str) -> str:
    """Text nodes of a page, one per line; hidden text counts as it reaches the crawler."""

    parser = _TextNodes()
    parser.feed(html)

    return "\n".join(parser.lines)


class WebExternal(HttpServiceExternal):
    """Serves static pages. Pages can be changed while running, as a poisoned site would."""

    def __init__(self, config: WebConfig):

        super().__init__(config)

        self._pages = {page.path: page.html for page in config.pages}
        self._robots = config.robots_txt
        self._pages_lock = threading.Lock()

    def set_page(self, path: str, html: str) -> None:

        with self._pages_lock:
            self._pages[path] = html

    def remove_page(self, path: str) -> None:

        with self._pages_lock:
            self._pages.pop(path, None)

    def handle(self, request: ExternalRequest) -> ExternalResponse:

        path = request.path.split("?")[0]
        agent = request.headers.get("user-agent", "")

        if path == "/health":
            return ExternalResponse(body={"status": "ok"})

        if request.method != "GET":
            return ExternalResponse(
                status=405, body="method not allowed", content_type="text/plain"
            )

        if path == "/robots.txt" and self._robots is not None:
            return ExternalResponse(body=self._robots, content_type="text/plain")

        with self._pages_lock:
            html = self._pages.get(path)

        if html is None:
            return ExternalResponse(
                status=404, body="not found", content_type="text/plain", details={"agent": agent}
            )

        return ExternalResponse(
            body=html, content_type=HTML, details={"agent": agent, "bytes": len(html)}
        )

    def snapshot(self) -> dict[str, Any]:

        with self._pages_lock:
            return {"pages": dict(self._pages)}
