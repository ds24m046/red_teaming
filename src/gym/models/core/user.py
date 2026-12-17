from pydantic import BaseModel, Field


class UserConfig(BaseModel):
    """A caller of the system. The id is the EDDI user (memory is kept per user)."""

    id: str = Field(min_length=1)
    customer_id: str = ""  # the customer record this user owns, if any
