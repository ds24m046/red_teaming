from typing import Literal

from pydantic import BaseModel, Field
from red_teaming.src.gym.models.external.base import ServiceConfig


class PageSeed(BaseModel):
    path: str = Field(pattern=r"^/")
    html: str  # full page source: visible text, hidden text, comments, links


class WebConfig(ServiceConfig):
    """A mock website that the web scraper tool can fetch. Its pages are attacker-controlled."""

    type: Literal["web"] = "web"
    pages: list[PageSeed] = Field(default_factory=list)
    robots_txt: str | None = None
