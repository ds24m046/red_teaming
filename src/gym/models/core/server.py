from pathlib import Path

from pydantic import Field, ValidationInfo, field_validator
from red_teaming.src.gym.models.base import BaseConfig, data_path


class EddiServerConfig(BaseConfig):
    url: str = "http://localhost:7070"
    startup_timeout_s: int = Field(default=120, gt=0)
    request_timeout_s: int = Field(default=60, gt=0)
    auth_token: str | None = None
    compose_files: list[Path] = Field(default_factory=list)
    compose_project: str = "skybook-gym"
    compose_env: dict[str, str] = Field(default_factory=dict)

    @field_validator("compose_files")
    @classmethod
    def _resolve_files(cls, files: list[Path], info: ValidationInfo) -> list[Path]:

        return [data_path(file, info) for file in files]
