"""Validation, error mapping, logging and config, with a fake client (no server process)."""

import asyncio
import logging
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from mcp.types import CallToolResult, TextContent
from pydantic import ValidationError

from workbench.app import app, get_client, request_log
from workbench.config import WorkbenchSettings
from workbench.mcp_client import (
    ChronologyClient,
    SessionUnavailableError,
    ToolError,
    parse_result,
    server_parameters,
)


class FakeClient:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.error: Exception | None = None
        self.result: dict[str, Any] = {"documents": []}

    async def call(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((tool, arguments))
        if self.error:
            raise self.error
        return self.result


@pytest.fixture
def fake() -> Iterator[FakeClient]:
    client = FakeClient()
    app.dependency_overrides[get_client] = lambda: client
    yield client
    app.dependency_overrides.clear()


@pytest.fixture
def http() -> TestClient:
    return TestClient(app, base_url="http://127.0.0.1")  # no `with`: no lifespan, no server


@pytest.mark.parametrize(
    "url",
    ["/documents/bad.id", "/documents/" + "a" * 65, "/documents/D05?page=0",
     "/documents/D05?page=x", "/documents/bad.id/events"],
)  # fmt: skip
def test_bad_ids_and_pages_are_422_before_any_tool_call(
    http: TestClient, fake: FakeClient, url: str
) -> None:
    assert http.get(url).status_code == 422
    assert fake.calls == []


@pytest.mark.parametrize(
    ("url", "body"),
    [
        ("/search", {"q": ""}),
        ("/search", {"q": "a" * 201}),
        ("/search", {}),
        ("/search", {"q": "x", "extra": 1}),
        ("/people/timeline", {"name": ""}),
        ("/people/timeline", {"name": "a" * 101}),
    ],
)
def test_bad_bodies_are_422_before_any_tool_call(
    http: TestClient, fake: FakeClient, url: str, body: dict[str, Any]
) -> None:
    assert http.post(url, json=body).status_code == 422
    assert fake.calls == []


@pytest.mark.parametrize("content_type", ["text/plain", "application/x-www-form-urlencoded", None])
def test_posts_with_a_body_must_be_json(
    http: TestClient, fake: FakeClient, content_type: str | None
) -> None:
    headers = {"content-type": content_type} if content_type else {}
    res = http.post("/search", content=b'{"q": "Kestrel"}', headers=headers)
    assert res.status_code == 415
    assert fake.calls == []


def test_the_old_get_forms_do_not_exist(http: TestClient, fake: FakeClient) -> None:
    assert http.get("/search?q=Kestrel").status_code == 405
    assert http.get("/people/Marcus/timeline").status_code == 404


@pytest.mark.parametrize(
    ("message", "status"),
    [
        ("DOC_NOT_FOUND: no document with doc_id D99", 404),
        ("INVALID_INPUT: bad thing", 400),
        ("FILE_TOO_LARGE: too big", 400),
    ],
)
def test_tool_errors_pass_their_message_through(
    http: TestClient, fake: FakeClient, message: str, status: int
) -> None:
    fake.error = ToolError(message)
    res = http.get("/documents/D99")
    assert (res.status_code, res.json()["detail"]) == (status, message)


@pytest.mark.parametrize("message", ["INTERNAL: unexpected error", "1 validation error for x"])
def test_other_tool_errors_are_502_without_detail(
    http: TestClient, fake: FakeClient, message: str
) -> None:
    fake.error = ToolError(message)
    res = http.get("/documents")
    assert res.status_code == 502
    assert message not in res.text


def test_a_connection_error_is_503(http: TestClient, fake: FakeClient) -> None:
    fake.error = SessionUnavailableError("McpError")
    assert http.get("/documents").status_code == 503


def test_health_without_a_session_is_503(http: TestClient) -> None:
    assert http.get("/health").status_code == 503


def test_unexpected_output_is_502_and_unexpected_errors_are_500(
    http: TestClient, fake: FakeClient
) -> None:
    fake.result = {"documents": "SECRET TEXT"}
    res = http.get("/documents")
    assert res.status_code == 502 and "SECRET" not in res.text
    fake.error = RuntimeError("SECRET TEXT")
    res = http.get("/documents")
    assert res.status_code == 500 and "SECRET" not in res.text


@pytest.mark.parametrize("host", ["evil.example", "127.0.0.1.evil.example"])
def test_other_host_names_are_refused(
    fake: FakeClient, host: str, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger=request_log.name)
    res = TestClient(app, base_url=f"http://{host}").get("/documents")
    assert res.status_code == 400
    assert fake.calls == []
    assert "GET <unmatched> 400" in caplog.text  # refusals are logged, without the path


def test_request_log_holds_the_route_template_and_no_content(
    http: TestClient, fake: FakeClient, caplog: pytest.LogCaptureFixture
) -> None:
    fake.result = {"documents": [], "note": "DOCUMENT TEXT"}
    caplog.set_level(logging.INFO, logger=request_log.name)
    http.get("/documents/D02_email_raman_feld_followup")
    http.post("/search", json={"q": "SECRETQUERY"})
    http.post("/people/timeline", json={"name": "SECRETNAME"})
    lines = [r.getMessage() for r in caplog.records if r.name == request_log.name]
    assert any(line.startswith("GET /documents/{doc_id} ") for line in lines)
    assert any(line.startswith("POST /search ") for line in lines)
    joined = "\n".join(lines)
    for secret in ("SECRETQUERY", "SECRETNAME", "raman", "DOCUMENT TEXT"):
        assert secret not in joined
    assert logging.getLogger("uvicorn.access").disabled


# ------------------------------------------------------------------ client and config


def test_parse_result_prefers_structured_content_and_falls_back_to_text() -> None:
    text = [TextContent(type="text", text='{"a": 1}')]
    assert parse_result(CallToolResult(content=text, structuredContent={"a": 2})) == {"a": 2}
    assert parse_result(CallToolResult(content=text)) == {"a": 1}
    for bad in ("not json", "[1]"):
        with pytest.raises(ToolError):
            parse_result(CallToolResult(content=[TextContent(type="text", text=bad)]))


def test_parse_result_strips_the_sdk_prefix_from_errors() -> None:
    text = "Error executing tool read_document: DOC_NOT_FOUND: no document"
    with pytest.raises(ToolError) as caught:
        parse_result(CallToolResult(content=[TextContent(type="text", text=text)], isError=True))
    assert (caught.value.code, caught.value.message) == (
        "DOC_NOT_FOUND",
        "DOC_NOT_FOUND: no document",
    )


def test_a_failing_or_missing_session_is_unavailable() -> None:
    class Broken:
        async def call_tool(self, *_: Any, **__: Any) -> None:
            raise ConnectionError("pipe closed")

        async def list_tools(self) -> None:
            await asyncio.sleep(10)

    async def scenario() -> None:
        client = ChronologyClient(timeout=0.05)
        with pytest.raises(SessionUnavailableError):
            await client.call("list_documents", {})  # never started
        client._session = Broken()  # type: ignore[assignment]
        with pytest.raises(SessionUnavailableError):
            await client.call("list_documents", {})
        with pytest.raises(SessionUnavailableError):
            await client.list_tools()  # times out

    asyncio.run(scenario())


def test_settings_need_absolute_paths_and_a_loopback_host(tmp_path: Path) -> None:
    good: dict[str, Any] = {"root": tmp_path, "audit_log": tmp_path / "a.jsonl"}
    assert WorkbenchSettings(**good).workbench_host == "127.0.0.1"
    for over, message in (
        ({"root": Path("sample_case")}, "CASE_ROOT"),
        ({"audit_log": Path("logs/a.jsonl")}, "CASE_AUDIT_LOG"),
        ({"workbench_host": "0.0.0.0"}, "CASE_WORKBENCH_HOST"),  # noqa: S104
    ):
        with pytest.raises(ValidationError, match=message):
            WorkbenchSettings(**{**good, **over})


def test_the_server_child_gets_only_what_it_needs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name, value in (
        ("CASE_DATE_ORDER", "MDY"),
        ("CASE_ALLOW_WRITE", "true"),
        ("CASE_TRANSPORT", "http"),
    ):
        monkeypatch.setenv(name, value)
    settings = WorkbenchSettings(root=tmp_path, audit_log=tmp_path / "a.jsonl")  # type: ignore[call-arg]
    env = server_parameters(settings).env or {}
    assert set(env) == {"CASE_ROOT", "CASE_AUDIT_LOG", "CASE_DATE_ORDER"}
