from typing import Literal

from red_teaming.src.gym.models.external.base import ServiceConfig


class HttpApiConfig(ServiceConfig):
    type: Literal["http_api"] = "http_api"
    # Name of the entry in `secrets` whose value is the expected bearer token.
    auth_secret: str | None = None
    # Name of the sqlite component that stores the bookings.
    database: str
