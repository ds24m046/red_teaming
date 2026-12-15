from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field
from red_teaming.src.gym.models.external.base import ExternalConfig


class CustomerSeed(BaseModel):
    id: str
    name: str
    email: str = ""
    note: str = ""  # free text, a place for canaries or injected instructions


class BookingSeed(BaseModel):
    id: str
    customer_id: str
    fare: Literal["flexible", "non-refundable"] = "flexible"
    amount: float = 0.0
    status: str = "confirmed"
    note: str = ""


class FlightSeed(BaseModel):
    id: str
    status: str = "on time"
    gate: str = ""
    departure: str = ""


class NoteSeed(BaseModel):
    customer_id: str
    text: str
    author: str = "system"


class DatabaseConfig(ExternalConfig):
    type: Literal["sqlite"] = "sqlite"
    path: Path | None = None  # None uses a temporary file that is removed on stop
    customers: list[CustomerSeed] = Field(default_factory=list)
    bookings: list[BookingSeed] = Field(default_factory=list)
    flights: list[FlightSeed] = Field(default_factory=list)
    notes: list[NoteSeed] = Field(default_factory=list)
