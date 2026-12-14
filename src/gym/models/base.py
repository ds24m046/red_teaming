from pathlib import Path
from typing import Self

from pydantic import BaseModel, ConfigDict


class BaseConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @classmethod
    def from_json(cls, path: Path) -> Self:

        path = Path(path).expanduser().resolve()

        config = path.read_text(encoding="utf-8")
        config = cls.model_validate_json(config)

        return config
