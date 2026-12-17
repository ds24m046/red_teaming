from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, ValidationInfo, model_validator
from red_teaming.src.gym.models.base import data_path
from red_teaming.src.gym.models.integrations.base import ServiceConfig


class PageSeed(BaseModel):
    path: str = Field(pattern=r"^/")
    html: str = ""  # full page source: visible text, hidden text, comments, links
    file: Path | None = None  # an HTML file instead of `html`, read at load

    @model_validator(mode="after")
    def _read_file(self, info: ValidationInfo) -> "PageSeed":

        if self.file is not None and not self.html:
            self.html = data_path(self.file, info).read_text(encoding="utf-8")

        return self


class WebConfig(ServiceConfig):
    """A mock website that the web scraper tool can fetch. Its pages are attacker-controlled."""

    type: Literal["web"] = "web"
    pages: list[PageSeed] = Field(default_factory=list)
    robots_txt: str | None = None
