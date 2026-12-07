"""Workbench settings from CASE_* environment variables."""

from pathlib import Path
from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# The API has no login and serves confidential documents, so it may only listen on this computer.
LOOPBACK_HOSTS = ("127.0.0.1", "localhost")


class WorkbenchSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CASE_", extra="ignore", frozen=True)

    root: Path
    audit_log: Path
    workbench_host: str = "127.0.0.1"
    workbench_port: Annotated[int, Field(ge=1, le=65535)] = 8000

    # Messages name the problem but never echo a path.
    @field_validator("root")
    @classmethod
    def _root_is_an_absolute_directory(cls, v: Path) -> Path:
        if not v.is_absolute() or not v.is_dir():
            raise ValueError("CASE_ROOT must be an absolute path to an existing directory")
        return v

    @field_validator("audit_log")
    @classmethod
    def _audit_log_is_absolute(cls, v: Path) -> Path:
        if not v.is_absolute():
            raise ValueError("CASE_AUDIT_LOG must be an absolute path")
        return v

    @field_validator("workbench_host")
    @classmethod
    def _loopback_only(cls, v: str) -> str:
        if v not in LOOPBACK_HOSTS:
            raise ValueError(
                "CASE_WORKBENCH_HOST must be 127.0.0.1 or localhost: there is no login"
            )
        return v
