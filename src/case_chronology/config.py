"""Settings loaded from CASE_* environment variables."""

from pathlib import Path
from typing import Annotated, Literal, Self
from urllib.parse import urlparse

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# Addresses that mean "every interface". The server only compares against these to warn; it never
# binds to them by default, so both scanners' "binds to all interfaces" rules are false alarms here.
WILDCARD_HOSTS = ("0.0.0.0", "::", "")  # noqa: S104  # nosec B104
_LOOPBACK = ("127.0.0.1", "localhost", "::1")


# A tenant is a GUID or a domain name; ids are letters, digits and a few separators. Both end up in
# URLs, so anything else (slashes, spaces, "?") is refused at startup.
_HOST_LIKE = r"^[A-Za-z0-9.-]{1,255}$"
_GRAPH_ID = r"^[A-Za-z0-9!_=.-]{1,256}$"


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
    # HTTP auth mode (ADR-009): "bearer" = the shared token above; "oauth" = validate JWTs from an
    # identity provider (this server is only the resource server). Exactly one is active.
    auth_mode: Literal["bearer", "oauth"] = "bearer"
    auth_issuer: str | None = None
    auth_audience: str | None = None  # this server's resource URL, e.g. http://127.0.0.1:8765/mcp
    auth_jwks_url: str | None = None  # optional: otherwise discovered from the issuer
    # NoDecode: keep the raw string so _split_list can read "a,b" (the default is JSON only).
    allowed_origins: Annotated[list[str], NoDecode] = []
    allowed_hosts: Annotated[list[str], NoDecode] = []

    # Document source (ADR-010). "local" reads CASE_ROOT; "graph" reads one SharePoint/OneDrive
    # folder. CASE_ROOT is still required with "graph": cast.yaml is read from it (a local
    # config folder), and exports must stay outside it.
    source: Literal["local", "graph"] = "local"
    graph_tenant_id: Annotated[str, Field(pattern=_HOST_LIKE)] | None = None
    graph_client_id: Annotated[str, Field(pattern=_HOST_LIKE)] | None = None
    # SecretStr: repr/str show "**********", so a stray log line cannot print the secret.
    graph_client_secret: SecretStr | None = None
    graph_certificate_path: Path | None = None
    graph_certificate_thumbprint: Annotated[str, Field(pattern=r"^[0-9a-fA-F]{40,64}$")] | None = (
        None
    )
    # Ids are interpolated into URLs, so only characters Graph ids use are accepted.
    graph_drive_id: Annotated[str, Field(pattern=_GRAPH_ID)] | None = None
    graph_folder_item_id: Annotated[str, Field(pattern=_GRAPH_ID)] | None = None

    @model_validator(mode="after")
    def _graph_needs_its_settings(self) -> Self:
        if self.source != "graph":
            return self
        # Each message names the variable (never a value) so the fix is obvious.
        for env_name, value in (
            ("CASE_GRAPH_TENANT_ID", self.graph_tenant_id),
            ("CASE_GRAPH_CLIENT_ID", self.graph_client_id),
            ("CASE_GRAPH_DRIVE_ID", self.graph_drive_id),
            ("CASE_GRAPH_FOLDER_ITEM_ID", self.graph_folder_item_id),
        ):
            if value is None:
                raise ValueError(f"{env_name} is required when source is graph")
        has_secret = self.graph_client_secret is not None
        has_cert = self.graph_certificate_path is not None
        if has_secret == has_cert:  # neither, or both
            raise ValueError(
                "set exactly one of CASE_GRAPH_CLIENT_SECRET or CASE_GRAPH_CERTIFICATE_PATH"
            )
        if has_cert and self.graph_certificate_thumbprint is None:
            raise ValueError("CASE_GRAPH_CERTIFICATE_THUMBPRINT is required with a certificate")
        return self

    @field_validator("allowed_origins", "allowed_hosts", mode="before")
    @classmethod
    def _comma_separated(cls, v: object) -> object:
        return _split_list(v)

    @field_validator("auth_token_sha256")
    @classmethod
    def _lower_hash(cls, v: str | None) -> str | None:
        return v.lower() if v is not None else None

    @model_validator(mode="after")
    def _http_auth_is_one_complete_mode(self) -> Self:
        """HTTP needs exactly one fully configured auth mode; there is no open mode (ADR-009)."""
        if self.transport != "http":
            return self  # stdio needs no auth, and ignores these settings
        oauth_settings = (
            ("CASE_AUTH_ISSUER", self.auth_issuer),
            ("CASE_AUTH_AUDIENCE", self.auth_audience),
            ("CASE_AUTH_JWKS_URL", self.auth_jwks_url),
        )
        if self.auth_mode == "bearer":
            if self.auth_token_sha256 is None:
                raise ValueError("auth_token_sha256 is required when transport is http")
            for env_name, value in oauth_settings:
                if value is not None:
                    raise ValueError(f"{env_name} is only valid with CASE_AUTH_MODE=oauth")
            return self
        if self.auth_token_sha256 is not None:
            raise ValueError("CASE_AUTH_TOKEN_SHA256 is only valid with CASE_AUTH_MODE=bearer")
        for env_name, value in oauth_settings[:2]:
            if value is None:
                raise ValueError(f"{env_name} is required when auth mode is oauth")
        return self

    @field_validator("auth_issuer", "auth_audience", "auth_jwks_url")
    @classmethod
    def _oauth_url_is_https_or_loopback(cls, v: str | None) -> str | None:
        if v is None:
            return None
        parsed = urlparse(v)
        if parsed.scheme == "https" and parsed.hostname:
            return v
        if parsed.scheme == "http" and parsed.hostname in _LOOPBACK:
            return v  # plain http only for a local identity provider (the Keycloak test set-up)
        raise ValueError("must be an https URL (http only for localhost)")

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
