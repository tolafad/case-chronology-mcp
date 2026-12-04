"""Settings loaded from CASE_* environment variables."""

from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# Addresses that mean "every interface". The server only compares against these to warn; it never
# binds to them by default, so both scanners' "binds to all interfaces" rules are false alarms here.
WILDCARD_HOSTS = ("0.0.0.0", "::", "")  # noqa: S104  # nosec B104


def _split_list(value: object) -> object:
    """Accept `a,b` from the environment (pydantic-settings would otherwise demand JSON)."""
    if isinstance(value, str):
        return [part.strip() for part in value.split(",") if part.strip()]
    return value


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
    # HTTP transport (ADR-009). stdio stays the default and needs none of these.
    transport: Literal["stdio", "http"] = "stdio"
    http_host: str = "127.0.0.1"
    http_port: Annotated[int, Field(ge=1, le=65535)] = 8765
    # Only the hash of the bearer token is configured, so the config never holds the secret.
    auth_token_sha256: Annotated[str, Field(pattern=r"^[0-9a-fA-F]{64}$")] | None = None
    # NoDecode: keep the raw string so _split_list can read "a,b" (the default is JSON only).
    allowed_origins: Annotated[list[str], NoDecode] = []
    allowed_hosts: Annotated[list[str], NoDecode] = []

    @field_validator("allowed_origins", "allowed_hosts", mode="before")
    @classmethod
    def _comma_separated(cls, v: object) -> object:
        return _split_list(v)

    @field_validator("auth_token_sha256")
    @classmethod
    def _lower_hash(cls, v: str | None) -> str | None:
        return v.lower() if v is not None else None

    @model_validator(mode="after")
    def _http_needs_a_token_hash(self) -> Self:
        if self.transport == "http" and self.auth_token_sha256 is None:
            # There is no unauthenticated HTTP mode (ADR-009).
            raise ValueError("auth_token_sha256 is required when transport is http")
        return self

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
