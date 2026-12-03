"""Settings loaded from CASE_* environment variables."""

from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration (pydantic-settings ~ Spring's @ConfigurationProperties)."""

    model_config = SettingsConfigDict(env_prefix="CASE_", extra="ignore", frozen=True)

    root: Path
    output_dir: Path | None = None
    allow_write: bool = False
    audit_log: Path = Path("logs") / "audit.jsonl"
    max_file_mb: Annotated[int, Field(ge=1, le=100)] = 10
    date_order: Literal["DMY", "MDY"] = "DMY"
    match_window_days: Annotated[int, Field(ge=0, le=365)] = 30
    name_match_threshold: Annotated[int, Field(ge=50, le=100)] = 88
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    @field_validator("root")
    @classmethod
    def _root_must_be_dir(cls, v: Path) -> Path:
        if not v.is_dir():
            # Do not echo the path: it may be sensitive and can reach the client.
            raise ValueError("root must be an existing directory")
        return v.resolve()

    @model_validator(mode="after")
    def _write_needs_output_dir(self) -> Self:
        if not self.allow_write:
            return self
        if self.output_dir is None:
            raise ValueError("output_dir is required when allow_write is true")
        # Messages never echo paths: they can reach the client.
        if not self.output_dir.is_dir():
            raise ValueError("output_dir must be an existing directory")
        if self.output_dir.resolve().is_relative_to(self.root):  # root is already resolved
            raise ValueError(
                "output_dir must not be inside root (keep exports out of the evidence)"
            )
        return self
