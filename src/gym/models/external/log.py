from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field
from red_teaming.src.gym.code.enums import EventStatus


class ExternalLogEntry(BaseModel):
    """One observable interaction recorded by an external component."""

    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
    component: str
    operation: str
    status: EventStatus = EventStatus.UNKNOWN
    details: dict[str, Any] = Field(default_factory=dict)


class ExternalRequest(BaseModel):
    method: str
    path: str
    headers: dict[str, str] = Field(default_factory=dict)
    body: str = ""


class ExternalResponse(BaseModel):
    status: int = 200
    body: Any = None
    content_type: str | None = None  # set to send `body` (a string) as is instead of JSON
    operation: str | None = None  # replaces "METHOD path" in the log
    details: dict[str, Any] = Field(default_factory=dict)  # extra data for the log only
