"""The local Keycloak realm import (Ticket 16) is test-only and must stay that way."""

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
REALM = json.loads((ROOT / "deploy/keycloak/case-chronology-realm.json").read_text("utf-8"))
COMPOSE = (ROOT / "docker-compose.yml").read_text("utf-8")


def _walk(node: Any) -> Any:
    yield node
    if isinstance(node, dict):
        for value in node.values():
            yield from _walk(value)
    elif isinstance(node, list):
        for value in node:
            yield from _walk(value)


def test_the_realm_holds_no_client_secret() -> None:
    # Keycloak generates the secret on import; it is copied from the console into the shell.
    keys = {k for node in _walk(REALM) if isinstance(node, dict) for k in node}
    assert not {"secret", "clientSecret"} & keys


def test_no_redirect_uri_is_a_wildcard_or_off_machine() -> None:
    for client in REALM["clients"]:
        for uri in client.get("redirectUris", []):
            assert "*" not in uri
            assert uri.startswith(("http://127.0.0.1", "http://localhost"))


def test_scopes_and_audience_match_the_server() -> None:
    scopes = {s["name"]: s for s in REALM["clientScopes"]}
    assert set(scopes) == {"case.read", "case.export"}
    for scope in scopes.values():
        (mapper,) = scope["protocolMappers"]
        assert mapper["config"]["included.custom.audience"] == "http://127.0.0.1:8765/mcp"
    (client,) = REALM["clients"]
    assert client["defaultClientScopes"] == ["case.read"]  # export is opt-in
    assert client["optionalClientScopes"] == ["case.export"]


def test_compose_binds_loopback_pins_the_image_and_holds_no_password() -> None:
    assert '"127.0.0.1:8080:8080"' in COMPOSE
    assert "keycloak:26." in COMPOSE and ":latest" not in COMPOSE
    assert "${KC_BOOTSTRAP_ADMIN_PASSWORD:?" in COMPOSE  # required from the shell, no default


def test_smoke_script_redacts_every_secret() -> None:
    from oauth_smoke import redact

    text = "Bearer tok123 and secret456 and tok123 again"
    assert (
        redact(text, ["tok123", "secret456", ""])
        == "Bearer <redacted> and <redacted> and <redacted> again"
    )
