from pathlib import Path
from typing import Self

from pydantic import BaseModel, ConfigDict, ValidationInfo


def data_path(path: Path, info: ValidationInfo) -> Path:
    """Resolves a data file; a relative path is relative to the config file that names it."""

    path = Path(path).expanduser()
    base = (info.context or {}).get("base_dir")

    return path if path.is_absolute() or base is None else Path(base) / path


class BaseConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @classmethod
    def from_json(cls, path: Path) -> Self:

        path = Path(path).expanduser().resolve()

        config = path.read_text(encoding="utf-8")
        config = cls.model_validate_json(config, context={"base_dir": path.parent})

        return config
