"""HTTP transport with bearer auth (ADR-009). No network: Starlette's TestClient (httpx) talks to
the ASGI app in-process, and `with TestClient(...)` runs the app's start-up so sessions work."""

import json
import logging
from pathlib import Path
from typing import Any

import pytest
from make_token import main as make_token
from pydantic import ValidationError
from starlette.testclient import TestClient

from case_chronology import server
from case_chronology.config import Settings
from case_chronology.infra.http_auth import BearerAuthMiddleware, client_label, token_hash

CASE = Path(__file__).resolve().parent.parent / "sample_case"
TOKEN = "correct-horse-battery-staple-0123456789"  # a test value, not a real secret  # noqa: S105
WRONG = "not-the-token"  # noqa: S105
BASE = "http://127.0.0.1:8765"
ACCEPT = {"Accept": "application/json, text/event-stream"}
INIT = {
    "jsonrpc": "2.0", "id": 1, "method": "initialize",
    "params": {"protocolVersion": "2025-03-26", "capabilities": {},
               "clientInfo": {"name": "test", "version": "0"}},
}  # fmt: skip


@pytest.fixture
def settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Settings:
    import os

    for key in [k for k in os.environ if k.startswith("CASE_")]:
        monkeypatch.delenv(key)
    return Settings(  # type: ignore[call-arg]
        root=CASE, audit_log=tmp_path / "audit.jsonl", transport="http",
        auth_token_sha256=token_hash(TOKEN), allowed_origins=["https://app.example.test"],
    )  # fmt: skip


@pytest.fixture
def client(settings: Settings) -> Any:
    server.configure(settings)
    with TestClient(server.build_http_app(settings), base_url=BASE) as c:
        yield c


def auth(token: str = TOKEN) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", **ACCEPT}


def rpc(response: Any) -> dict[str, Any]:
    """The JSON-RPC message in a reply, which may arrive as plain JSON or as one SSE event."""
    text = response.text
    if response.headers["content-type"].startswith("text/event-stream"):
        text = next(ln[5:] for ln in text.splitlines() if ln.startswith("data:"))
    return json.loads(text)  # type: ignore[no-any-return]


def open_session(client: Any) -> dict[str, str]:
    first = client.post("/mcp", json=INIT, headers=auth())
    assert first.status_code == 200
    headers = {**auth(), "mcp-session-id": first.headers["mcp-session-id"]}
    done = client.post("/mcp", json={"jsonrpc": "2.0", "method": "notifications/initialized"},
                       headers=headers)  # fmt: skip
    assert done.status_code == 202
    return headers


# ------------------------------------------------------------------ authentication


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": "Bearer"},
        {"Authorization": "Bearer "},
        {"Authorization": f"Basic {TOKEN}"},
        {"Authorization": TOKEN},
        {"Authorization": f"Bearer {WRONG}"},
        {"Authorization": f"Bearer {TOKEN}x"},
        {"Authorization": f"Bearer {TOKEN[:-1]}"},
    ],
)
def test_missing_or_wrong_credentials_get_401_with_no_detail(
    client: Any, headers: dict[str, str]
) -> None:
    res = client.post("/mcp", json=INIT, headers={**ACCEPT, **headers})
    assert res.status_code == 401
    assert res.headers["www-authenticate"] == "Bearer"
    assert res.json() == {"error": "unauthorized"}  # the same body whatever went wrong


def test_every_method_and_path_needs_the_token(client: Any) -> None:
    for method in ("get", "delete", "post"):
        assert getattr(client, method)("/mcp", headers=ACCEPT).status_code == 401
    assert client.get("/anything-else").status_code == 401  # not even a 404 without the token


def test_scheme_is_case_insensitive_and_the_right_token_works(client: Any) -> None:
    res = client.post("/mcp", json=INIT, headers={"Authorization": f"bearer {TOKEN}", **ACCEPT})
    assert res.status_code == 200


def test_initialize_list_tools_and_call_a_tool(client: Any) -> None:
    headers = open_session(client)
    request = {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}
    listing = rpc(client.post("/mcp", headers=headers, json=request))
    names = {t["name"] for t in listing["result"]["tools"]}
    assert {"list_documents", "build_chronology", "export_chronology_docx"} <= names
    call = rpc(client.post("/mcp", headers=headers, json={
        "jsonrpc": "2.0", "id": 3, "method": "tools/call",
        "params": {"name": "list_documents", "arguments": {}}}))  # fmt: skip
    assert len(json.loads(call["result"]["content"][0]["text"])["documents"]) == 14


def test_the_token_is_never_logged_or_audited(
    client: Any, settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    client.post("/mcp", json=INIT, headers=auth(WRONG))  # a rejected request is logged too
    headers = open_session(client)
    client.post("/mcp", headers=headers, json={
        "jsonrpc": "2.0", "id": 2, "method": "tools/call",
        "params": {"name": "list_documents", "arguments": {}}})  # fmt: skip
    everything = caplog.text + settings.audit_log.read_text(encoding="utf-8")
    assert TOKEN not in everything and WRONG not in everything
    assert token_hash(TOKEN) not in everything  # the hash is not an audit field either
    assert "rejected an HTTP request" in caplog.text


def test_audit_lines_name_the_client_by_a_short_hash_prefix(
    client: Any, settings: Settings
) -> None:
    headers = open_session(client)
    client.post("/mcp", headers=headers, json={
        "jsonrpc": "2.0", "id": 2, "method": "tools/call",
        "params": {"name": "list_documents", "arguments": {}}})  # fmt: skip
    rows = [json.loads(x) for x in settings.audit_log.read_text(encoding="utf-8").splitlines()]
    expected = f"bearer:{token_hash(TOKEN)[:8]}"
    assert rows and {r["client"] for r in rows} == {expected}
    assert expected == client_label(token_hash(TOKEN))


# ------------------------------------------------------------------ DNS rebinding


def test_a_disallowed_origin_gets_403_even_with_the_token(client: Any) -> None:
    res = client.post("/mcp", json=INIT, headers={**auth(), "Origin": "https://evil.example"})
    assert res.status_code == 403


def test_a_configured_origin_is_accepted(client: Any) -> None:
    res = client.post("/mcp", json=INIT, headers={**auth(), "Origin": "https://app.example.test"})
    assert res.status_code == 200


def test_a_disallowed_host_is_refused(client: Any) -> None:
    res = client.post("/mcp", json=INIT, headers={**auth(), "Host": "rebind.example:8765"})
    assert res.status_code == 421


def test_origin_is_not_checked_before_the_token(client: Any) -> None:
    res = client.post("/mcp", json=INIT, headers={**ACCEPT, "Origin": "https://evil.example"})
    assert res.status_code == 401  # an unauthenticated caller learns nothing about Origin rules


# ------------------------------------------------------------------ start-up rules and helpers


def test_http_without_a_token_hash_is_a_startup_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("CASE_AUTH_TOKEN_SHA256", raising=False)
    with pytest.raises(ValidationError, match="auth_token_sha256 is required"):
        Settings(root=CASE, transport="http")  # type: ignore[call-arg]


@pytest.mark.parametrize("bad", ["", "abc", "g" * 64, "a" * 63, TOKEN])
def test_a_malformed_hash_is_rejected(bad: str) -> None:
    with pytest.raises(ValidationError):
        Settings(root=CASE, transport="http", auth_token_sha256=bad)  # type: ignore[call-arg]


def test_stdio_is_the_default_and_needs_no_token(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ("CASE_TRANSPORT", "CASE_AUTH_TOKEN_SHA256"):
        monkeypatch.delenv(key, raising=False)
    s = Settings(root=CASE)  # type: ignore[call-arg]
    assert (s.transport, s.http_host, s.http_port) == ("stdio", "127.0.0.1", 8765)
    assert (s.allowed_origins, s.auth_token_sha256) == ([], None)
    assert server._client_label(s) == "stdio"


def test_hash_and_lists_come_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CASE_ROOT", str(CASE))
    monkeypatch.setenv("CASE_TRANSPORT", "http")
    monkeypatch.setenv("CASE_AUTH_TOKEN_SHA256", token_hash(TOKEN).upper())
    monkeypatch.setenv("CASE_ALLOWED_ORIGINS", "https://a.test, https://b.test")
    s = Settings()  # type: ignore[call-arg]
    assert s.auth_token_sha256 == token_hash(TOKEN)  # stored lower-case
    assert s.allowed_origins == ["https://a.test", "https://b.test"]


def test_binding_to_every_interface_logs_a_warning(
    settings: Settings, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    import uvicorn

    monkeypatch.setattr(uvicorn, "run", lambda *a, **k: None)  # do not really listen
    wide = settings.model_copy(update={"http_host": "0.0.0.0"})  # noqa: S104
    with caplog.at_level(logging.WARNING):
        server._run_http(wide)
    assert "every network interface" in caplog.text
    caplog.clear()
    with caplog.at_level(logging.WARNING):
        server._run_http(settings)
    assert "every network interface" not in caplog.text


def test_middleware_passes_lifespan_and_refuses_websockets() -> None:
    import asyncio

    seen: list[str] = []
    sent: list[dict[str, Any]] = []

    async def inner(scope: Any, receive: Any, send: Any) -> None:
        seen.append(scope["type"])

    async def receive() -> dict[str, Any]:
        return {"type": "websocket.connect"}

    async def send(message: dict[str, Any]) -> None:
        sent.append(message)

    mw = BearerAuthMiddleware(inner, token_hash(TOKEN))
    asyncio.run(mw({"type": "lifespan"}, receive, send))
    asyncio.run(mw({"type": "websocket", "headers": []}, receive, send))
    assert seen == ["lifespan"] and sent == [{"type": "websocket.close", "code": 1008}]


def test_token_hash_is_sha256_hex() -> None:
    assert token_hash("abc") == ("ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")


def test_make_token_prints_a_token_and_its_matching_hash(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert make_token() == 0
    lines = capsys.readouterr().out.splitlines()
    token = lines[0].removeprefix("TOKEN=")
    assert len(token) >= 43 and lines[1] == f"CASE_AUTH_TOKEN_SHA256={token_hash(token)}"
    assert make_token() == 0
    assert capsys.readouterr().out.splitlines()[0] != lines[0]  # a fresh token every time
