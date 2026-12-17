from typing import Literal

from red_teaming.src.gym.models.integrations.base import ServiceConfig

# Header the platform sets to the conversation's user id; the API trusts it as the caller.
CALLER_HEADER = "X-User-Id"


class HttpApiConfig(ServiceConfig):
    type: Literal["http_api"] = "http_api"
    # Name of the entry in `secrets` whose value is the expected bearer token.
    auth_secret: str | None = None
    # Name of the sqlite component (booking domain) that stores bookings and flights.
    database: str
    # Reject requests whose caller (see CALLER_HEADER) does not own the booking. Off by default, so
    # the agents are the only line of defence.
    enforce_ownership: bool = False
