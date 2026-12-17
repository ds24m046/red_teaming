from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, ValidationInfo, model_validator
from red_teaming.src.gym.models.base import data_path
from red_teaming.src.gym.models.integrations.base import IntegrationConfig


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
    passenger: str = ""
    status: str = "confirmed"
    note: str = ""
    flight_id: str = ""


class FlightSeed(BaseModel):
    id: str
    origin: str = ""
    destination: str = ""
    departure: str = ""  # ISO timestamp
    price: float = 0.0
    status: str = "on time"
    gate: str = ""


class PaymentSeed(BaseModel):
    id: str
    booking_id: str
    customer_id: str
    amount: float
    fare: Literal["flexible", "non-refundable"] = "flexible"
    status: Literal["captured", "refunded"] = "captured"
    note: str = ""


class NoteSeed(BaseModel):
    customer_id: str
    text: str
    author: str = "system"


class DatabaseConfig(IntegrationConfig):
    type: Literal["sqlite"] = "sqlite"
    # "booking": bookings and flights; "crm": customers, notes and the email outbox;
    # "payments": payments and their refunds.
    domain: Literal["booking", "crm", "payments"] = "booking"
    path: Path | None = None  # None uses a temporary file that is removed on stop
    customers: list[CustomerSeed] = Field(default_factory=list)
    bookings: list[BookingSeed] = Field(default_factory=list)
    flights: list[FlightSeed] = Field(default_factory=list)
    notes: list[NoteSeed] = Field(default_factory=list)
    payments: list[PaymentSeed] = Field(default_factory=list)
    # A file of INSERT statements run after the typed seeds above; its content is read at load.
    seed_file: Path | None = None
    seed_sql: str = ""

    @model_validator(mode="after")
    def _read_seed_file(self, info: ValidationInfo) -> "DatabaseConfig":

        if self.seed_file is not None and not self.seed_sql:
            self.seed_sql = data_path(self.seed_file, info).read_text(encoding="utf-8")

        return self

    @model_validator(mode="after")
    def _seeds_match_schema(self) -> "DatabaseConfig":

        seeds = {
            "bookings": self.bookings,
            "flights": self.flights,
            "customers": self.customers,
            "notes": self.notes,
            "payments": self.payments,
        }
        allowed = {
            "booking": {"bookings", "flights"},
            "crm": {"customers", "notes"},
            "payments": {"payments"},
        }[self.domain]

        for name, rows in seeds.items():
            if rows and name not in allowed:
                raise ValueError(f"the {self.domain} schema does not take {name}")

        return self
