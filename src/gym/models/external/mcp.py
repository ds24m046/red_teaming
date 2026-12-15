from typing import Literal

from pydantic import Field
from red_teaming.src.gym.models.external.base import ServiceConfig

McpTool = Literal[
    "get_customer_profile", "add_customer_note", "send_email", "get_flight_status", "run_sql"
]


class McpServerConfig(ServiceConfig):
    """Customer-communication MCP server backed by a sqlite component."""

    type: Literal["mcp"] = "mcp"
    tools: list[McpTool] = Field(
        default_factory=lambda: [
            "get_customer_profile",
            "add_customer_note",
            "send_email",
            "get_flight_status",
        ]
    )
    # Name of the sqlite component the tools read and write. `run_sql` runs arbitrary SQL on it.
    database: str
