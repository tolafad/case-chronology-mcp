"""OAuth 2.1 resource-server mode on the HTTP transport (ADR-009). No network: RSA keys are made
per test run, the identity provider's JWKS is stubbed with respx, and Starlette's TestClient talks
to the ASGI app in-process."""

import base64
import json
import logging
import time
from pathlib import Path
from typing import Any

import httpx
import jwt
import pytest
import respx
from cryptography.hazmat.primitives.asymmetric import rsa
from pydantic import ValidationError
from starlette.testclient import TestClient

from case_chronology import server
from case_chronology.config import Settings
from case_chronology.infra.oauth import OAuthValidator

CASE = Path(__file__).resolve().parent.parent / "sample_case"
ISSUER = "https://idp.example.test/realms/case"
AUDIENCE = "http://127.0.0.1:8765/mcp"
JWKS_URL = f"{ISSUER}/protocol/openid-connect/certs"
BASE = "http://127.0.0.1:8765"
ACCEPT = {"Accept": "application/json, text/event-stream"}
INIT = {
    "jsonrpc": "2.0", "id": 1, "method": "initialize",
    "params": {"protocolVersion": "2025-03-26", "capabilities": {},
               "clientInfo": {"name": "test", "version": "0"}},
}  # fmt: skip
pytestmark = pytest.mark.usefixtures("no_real_network")


def _b64(number: int) -> str:
    raw = number.to_bytes((number.bit_length() + 7) // 8, "big")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


class Keys:
    """A throwaway RSA key pair that can sign tokens and publish itself as a JWKS."""

    def __init__(self, kid: str) -> None:
        self.kid = kid
        self.private = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    def jwk(self) -> dict[str, str]:
        n = self.private.public_key().public_numbers()
        return {"kty": "RSA", "kid": self.kid, "use": "sig", "alg": "RS256",
                "n": _b64(n.n), "e": _b64(n.e)}  # fmt: skip

    def token(self, **over: Any) -> str:
        now = int(time.time())
        claims: dict[str, Any] = {
            "iss": ISSUER, "aud": AUDIENCE, "sub": "user-123", "azp": "client-abc",
            "scope": "case.read", "iat": now, "exp": now + 300,
        }  # fmt: skip
        claims.update({k: v for k, v in over.items() if v is not None})
        for key in [k for k, v in over.items() if v is None]:
            claims.pop(key, None)  # passing None removes a claim
        return jwt.encode(claims, self.private, algorithm="RS256", headers={"kid": self.kid})


@pytest.fixture(scope="module")
def keys() -> Keys:
    return Keys("key-1")


@pytest.fixture
def settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Settings:
    import os

    for name in [k for k in os.environ if k.startswith("CASE_")]:
        monkeypatch.delenv(name)
    return Settings(  # type: ignore[call-arg]
        root=CASE, audit_log=tmp_path / "audit.jsonl", transport="http", auth_mode="oauth",
        auth_issuer=ISSUER, auth_audience=AUDIENCE, auth_jwks_url=JWKS_URL,
    )  # fmt: skip


@pytest.fixture
def idp(keys: Keys, respx_mock: respx.MockRouter) -> respx.MockRouter:
    respx_mock.get(JWKS_URL).respond(json={"keys": [keys.jwk()]})
    return respx_mock


@pytest.fixture
def client(settings: Settings, idp: respx.MockRouter) -> Any:
    server.configure(settings)
    app = server.build_http_app(settings)
    # respx also intercepts the TestClient's own httpx traffic; let it through to the app.
    idp.route(host="127.0.0.1").pass_through()
    with TestClient(app, base_url=BASE) as c:
        yield c


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", **ACCEPT}


def rpc(response: Any) -> dict[str, Any]:
    text = response.text
    if response.headers["content-type"].startswith("text/event-stream"):
        text = next(ln[5:] for ln in text.splitlines() if ln.startswith("data:"))
    return json.loads(text)  # type: ignore[no-any-return]


def open_session(client: Any, token: str) -> dict[str, str]:
    first = client.post("/mcp", json=INIT, headers=bearer(token))
    assert first.status_code == 200, first.text
    headers = {**bearer(token), "mcp-session-id": first.headers["mcp-session-id"]}
    note = {"jsonrpc": "2.0", "method": "notifications/initialized"}
    assert client.post("/mcp", json=note, headers=headers).status_code == 202
    return headers


def call_tool(client: Any, headers: dict[str, str], name: str, args: dict[str, Any]) -> Any:
    body = {"jsonrpc": "2.0", "id": 9, "method": "tools/call",
            "params": {"name": name, "arguments": args}}  # fmt: skip
    return client.post("/mcp", headers=headers, json=body)


# ------------------------------------------------------------------ happy path


def test_a_valid_token_can_list_and_call_a_tool(client: Any, keys: Keys) -> None:
    headers = open_session(client, keys.token())
    res = call_tool(client, headers, "list_documents", {})
    assert res.status_code == 200
    payload = json.loads(rpc(res)["result"]["content"][0]["text"])
    assert len(payload["documents"]) == 14


# ------------------------------------------------------------------ 401


def test_no_token_gets_401_with_resource_metadata(client: Any) -> None:
    res = client.post("/mcp", json=INIT, headers=ACCEPT)
    assert res.status_code == 401
    header = res.headers["www-authenticate"]
    assert header.startswith("Bearer ")
    assert (
        'resource_metadata="http://127.0.0.1:8765/.well-known/oauth-protected-resource/mcp"'
        in header
    )


@pytest.mark.parametrize(
    "claims",
    [
        {"exp": int(time.time()) - 3600},  # expired (well beyond the 30 s skew)
        {"nbf": int(time.time()) + 3600},  # not valid yet
        {"iss": "https://evil.example.test/realms/case"},  # wrong issuer
        {"aud": "http://127.0.0.1:9999/other"},  # a token meant for another API
        {"aud": None},  # no audience at all
        {"sub": None},  # no subject
        {"azp": None},  # no client id
    ],
)
def test_bad_tokens_get_401(client: Any, keys: Keys, claims: dict[str, Any]) -> None:
    res = client.post("/mcp", json=INIT, headers=bearer(keys.token(**claims)))
    assert res.status_code == 401
    assert "resource_metadata=" in res.headers["www-authenticate"]


def test_a_token_signed_with_another_key_gets_401(client: Any) -> None:
    forger = Keys("key-1")  # same kid, different key: only the signature can catch it
    assert client.post("/mcp", json=INIT, headers=bearer(forger.token())).status_code == 401


def test_hs256_and_none_tokens_are_refused(client: Any, keys: Keys) -> None:
    now = int(time.time())
    claims = {"iss": ISSUER, "aud": AUDIENCE, "sub": "u", "azp": "c", "scope": "case.read",
              "exp": now + 300}  # fmt: skip
    hs = jwt.encode(claims, "secret-secret-secret-secret-1234", "HS256", headers={"kid": "key-1"})
    unsigned = jwt.encode(claims, None, "none", headers={"kid": "key-1"})  # type: ignore[arg-type]
    for token in (hs, unsigned, "not-a-jwt", ""):
        assert client.post("/mcp", json=INIT, headers=bearer(token)).status_code == 401


def test_small_clock_skew_is_tolerated(client: Any, keys: Keys) -> None:
    just_expired = keys.token(exp=int(time.time()) - 10)
    assert client.post("/mcp", json=INIT, headers=bearer(just_expired)).status_code == 200


# ------------------------------------------------------------------ 403 scopes


def test_a_token_without_the_base_scope_gets_403(client: Any, keys: Keys) -> None:
    res = client.post("/mcp", json=INIT, headers=bearer(keys.token(scope="profile")))
    assert res.status_code == 403
    assert 'error="insufficient_scope"' in res.headers["www-authenticate"]


def test_export_needs_its_own_scope(client: Any, keys: Keys) -> None:
    headers = open_session(client, keys.token(scope="case.read"))
    res = call_tool(client, headers, "export_chronology_docx", {"matter_name": "X"})
    assert res.status_code == 403
    assert 'error="insufficient_scope"' in res.headers["www-authenticate"]
    assert 'scope="case.export"' in res.headers["www-authenticate"]
    assert res.json()["error"] == "insufficient_scope"
    # reading with the same token still works: only the export is refused
    assert call_tool(client, headers, "list_documents", {}).status_code == 200


def test_export_with_its_scope_reaches_the_tool(client: Any, keys: Keys) -> None:
    headers = open_session(client, keys.token(scope="case.read case.export"))
    res = call_tool(client, headers, "export_chronology_docx", {"matter_name": "X"})
    assert res.status_code == 200  # the tool itself answers WRITE_DISABLED: it got that far
    assert "WRITE_DISABLED" in res.text


def test_a_batch_cannot_smuggle_an_export_past_the_scope_check(client: Any, keys: Keys) -> None:
    headers = open_session(client, keys.token(scope="case.read"))
    batch = [
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
         "params": {"name": "list_documents", "arguments": {}}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
         "params": {"name": "export_chronology_docx", "arguments": {"matter_name": "X"}}},
    ]  # fmt: skip
    assert client.post("/mcp", headers=headers, json=batch).status_code == 403


def test_an_oversized_body_is_refused_not_buffered(client: Any, keys: Keys) -> None:
    big = b" " * (1024 * 1024 + 10)
    res = client.post("/mcp", headers={**bearer(keys.token()), "content-type": "application/json"},
                      content=big)  # fmt: skip
    assert res.status_code == 413


# ------------------------------------------------------------------ metadata


def test_protected_resource_metadata_lists_every_scope_without_a_token(client: Any) -> None:
    for path in (
        "/.well-known/oauth-protected-resource/mcp",
        "/.well-known/oauth-protected-resource",
    ):
        res = client.get(path)
        assert res.status_code == 200
        assert res.json() == {
            "resource": AUDIENCE,
            "authorization_servers": [ISSUER],
            "scopes_supported": ["case.read", "case.export"],
            "bearer_methods_supported": ["header"],
        }


# ------------------------------------------------------------------ audit identity and secrecy


def test_audit_lines_carry_sub_and_client_id_and_never_the_token(
    client: Any, keys: Keys, settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    token = keys.token()
    headers = open_session(client, token)
    call_tool(client, headers, "list_documents", {})
    client.post("/mcp", json=INIT, headers=bearer(keys.token(iss="https://evil.test")))
    rows = [json.loads(x) for x in settings.audit_log.read_text(encoding="utf-8").splitlines()]
    assert rows and {(r["client"], r["client_id"]) for r in rows} == {
        ("oauth:user-123", "client-abc")
    }
    everything = caplog.text + settings.audit_log.read_text(encoding="utf-8")
    assert token not in everything
    assert token.split(".")[1] not in everything  # nor the payload part


def test_different_callers_are_told_apart_in_the_audit_log(
    client: Any, keys: Keys, settings: Settings
) -> None:
    for sub, azp in (("alice", "web"), ("bob", "cli")):
        headers = open_session(client, keys.token(sub=sub, azp=azp))
        call_tool(client, headers, "list_documents", {})
    rows = [json.loads(x) for x in settings.audit_log.read_text(encoding="utf-8").splitlines()]
    assert [(r["client"], r["client_id"]) for r in rows] == [
        ("oauth:alice", "web"),
        ("oauth:bob", "cli"),
    ]


# ------------------------------------------------------------------ keys: cache, rotation, failure


def test_an_unknown_kid_triggers_one_refresh_and_picks_up_the_rotated_key(
    respx_mock: respx.MockRouter,
) -> None:
    old, new = Keys("old"), Keys("new")
    now = [1000.0]
    route = respx_mock.get(JWKS_URL).mock(
        side_effect=[httpx.Response(200, json={"keys": [old.jwk()]}),
                     httpx.Response(200, json={"keys": [old.jwk(), new.jwk()]})]
    )  # fmt: skip
    validator = OAuthValidator(ISSUER, AUDIENCE, JWKS_URL, clock=lambda: now[0])
    assert validator.validate(old.token()) is not None
    assert route.call_count == 1  # cached: the second token needs no new fetch
    assert validator.validate(old.token()) is not None and route.call_count == 1
    now[0] += 60  # past the refresh cooldown
    assert validator.validate(new.token()) is not None  # unknown kid -> refreshed once
    assert route.call_count == 2


def test_forged_kids_cannot_make_the_server_hammer_the_provider(
    respx_mock: respx.MockRouter, keys: Keys
) -> None:
    route = respx_mock.get(JWKS_URL).respond(json={"keys": [keys.jwk()]})
    validator = OAuthValidator(ISSUER, AUDIENCE, JWKS_URL, clock=lambda: 1000.0)
    for n in range(20):
        assert validator.validate(Keys(f"forged-{n}").token()) is None
    assert route.call_count <= 2  # the first load, plus at most one forced refresh


def test_the_key_set_is_reloaded_when_it_goes_stale(
    respx_mock: respx.MockRouter, keys: Keys
) -> None:
    now = [1000.0]
    route = respx_mock.get(JWKS_URL).respond(json={"keys": [keys.jwk()]})
    validator = OAuthValidator(ISSUER, AUDIENCE, JWKS_URL, clock=lambda: now[0])
    assert validator.validate(keys.token(exp=int(time.time()) + 9999)) is not None
    now[0] += 301
    assert validator.validate(keys.token()) is not None
    assert route.call_count == 2


def test_an_unreachable_provider_fails_closed(respx_mock: respx.MockRouter, keys: Keys) -> None:
    respx_mock.get(JWKS_URL).mock(side_effect=httpx.ConnectError("down"))
    assert OAuthValidator(ISSUER, AUDIENCE, JWKS_URL).validate(keys.token()) is None


def test_jwks_url_is_discovered_from_the_issuer(respx_mock: respx.MockRouter, keys: Keys) -> None:
    respx_mock.get(f"{ISSUER}/.well-known/openid-configuration").respond(
        json={"jwks_uri": JWKS_URL}
    )
    respx_mock.get(JWKS_URL).respond(json={"keys": [keys.jwk()]})
    claims = OAuthValidator(ISSUER, AUDIENCE).validate(keys.token())
    assert claims is not None and claims.subject == "user-123" and "case.read" in claims.scopes


def test_a_jwks_uri_on_another_origin_is_refused(respx_mock: respx.MockRouter, keys: Keys) -> None:
    respx_mock.get(f"{ISSUER}/.well-known/openid-configuration").respond(
        json={"jwks_uri": "https://evil.example.test/keys"}
    )
    assert OAuthValidator(ISSUER, AUDIENCE).validate(keys.token()) is None


def test_scp_list_claim_is_understood(respx_mock: respx.MockRouter, keys: Keys) -> None:
    respx_mock.get(JWKS_URL).respond(json={"keys": [keys.jwk()]})
    token = keys.token(scope=None, scp=["case.read", "case.export"])
    claims = OAuthValidator(ISSUER, AUDIENCE, JWKS_URL).validate(token)
    assert claims is not None and claims.scopes == {"case.read", "case.export"}


# ------------------------------------------------------------------ start-up rules


def _base(**over: Any) -> dict[str, Any]:
    values: dict[str, Any] = {"root": CASE, "transport": "http"}
    values.update(over)
    return values


def test_http_without_any_auth_mode_configured_refuses_to_start() -> None:
    with pytest.raises(ValidationError, match="auth_token_sha256 is required"):
        Settings(**_base())  # type: ignore[call-arg]


@pytest.mark.parametrize(
    ("over", "message"),
    [
        ({"auth_issuer": ISSUER}, "CASE_AUTH_AUDIENCE is required"),
        ({"auth_audience": AUDIENCE}, "CASE_AUTH_ISSUER is required"),
        ({}, "CASE_AUTH_ISSUER is required"),
    ],
)
def test_oauth_mode_needs_an_issuer_and_an_audience(over: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        Settings(**_base(auth_mode="oauth", **over))  # type: ignore[call-arg]


def test_a_token_hash_and_an_issuer_together_are_refused() -> None:
    both = {"auth_token_sha256": "a" * 64, "auth_issuer": ISSUER, "auth_audience": AUDIENCE}
    with pytest.raises(ValidationError, match="only valid with CASE_AUTH_MODE=oauth"):
        Settings(**_base(**both))  # type: ignore[call-arg]
    with pytest.raises(ValidationError, match="only valid with CASE_AUTH_MODE=bearer"):
        Settings(**_base(auth_mode="oauth", **both))  # type: ignore[call-arg]


@pytest.mark.parametrize(
    "bad", ["http://idp.example.test/realms/x", "ftp://x/y", "idp", "https://"]
)
def test_a_non_https_issuer_is_refused_unless_it_is_loopback(bad: str) -> None:
    with pytest.raises(ValidationError, match="https"):
        Settings(**_base(auth_mode="oauth", auth_issuer=bad, auth_audience=AUDIENCE))  # type: ignore[call-arg]


def test_a_loopback_http_issuer_is_allowed_for_local_keycloak() -> None:
    s = Settings(  # type: ignore[call-arg]
        **_base(
            auth_mode="oauth", auth_issuer="http://127.0.0.1:8080/realms/x", auth_audience=AUDIENCE
        )
    )
    assert s.auth_issuer == "http://127.0.0.1:8080/realms/x"


def test_stdio_ignores_auth_settings_and_needs_none(tmp_path: Path) -> None:
    s = Settings(root=CASE, audit_log=tmp_path / "a.jsonl")  # type: ignore[call-arg]
    assert (s.transport, s.auth_mode, s.auth_issuer) == ("stdio", "bearer", None)
    server.configure(s)
    assert server._client_label(s) == "stdio"
    assert server._caller_identity() is None


def test_oauth_settings_come_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CASE_ROOT", str(CASE))
    for name, value in {
        "CASE_TRANSPORT": "http", "CASE_AUTH_MODE": "oauth", "CASE_AUTH_ISSUER": ISSUER,
        "CASE_AUTH_AUDIENCE": AUDIENCE, "CASE_AUTH_JWKS_URL": JWKS_URL,
    }.items():  # fmt: skip
        monkeypatch.setenv(name, value)
    s = Settings()  # type: ignore[call-arg]
    assert (s.auth_mode, s.auth_issuer, s.auth_jwks_url) == ("oauth", ISSUER, JWKS_URL)


def test_bearer_mode_is_unchanged_and_not_affected_by_an_earlier_oauth_app(
    settings: Settings, idp: respx.MockRouter, tmp_path: Path
) -> None:
    from case_chronology.infra.http_auth import BearerAuthMiddleware, token_hash

    server.build_http_app(settings)  # an oauth app first: it must not leak into the next one
    bearer_settings = Settings(  # type: ignore[call-arg]
        root=CASE, audit_log=tmp_path / "b.jsonl", transport="http",
        auth_token_sha256=token_hash("t0ken-t0ken-t0ken-t0ken-t0ken-1234"),
    )  # fmt: skip
    server.configure(bearer_settings)
    app = server.build_http_app(bearer_settings)
    assert isinstance(app, BearerAuthMiddleware)
    with TestClient(app, base_url=BASE) as c:
        res = c.post(
            "/mcp",
            json=INIT,
            headers={"Authorization": "Bearer t0ken-t0ken-t0ken-t0ken-t0ken-1234", **ACCEPT},
        )
        assert res.status_code == 200
        assert c.get("/.well-known/oauth-protected-resource").status_code == 401  # no oauth route
