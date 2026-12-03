import asyncio
import importlib
import json
import sys
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import pytest
from mcp import ClientSession
from mcp.server.fastmcp import FastMCP
from mcp.shared.memory import create_connected_server_and_client_session
from pydantic import AnyUrl

from case_chronology import server
from case_chronology.config import Settings

CASE = Path(__file__).resolve().parent.parent / "sample_case"


def test_import_writes_nothing_to_stdout(capsys: pytest.CaptureFixture[str]) -> None:
    sys.modules.pop("case_chronology.server", None)
    module = importlib.import_module("case_chronology.server")
    assert capsys.readouterr().out == ""
    assert isinstance(module.mcp, FastMCP)
    assert module.mcp.name == "case-chronology"


@pytest.fixture
def audit_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    import os

    for key in list(os.environ):
        if key.startswith("CASE_"):
            monkeypatch.delenv(key)
    path = tmp_path / "audit.jsonl"
    server.configure(Settings(root=CASE, audit_log=path))
    return path


def run(fn: Callable[[ClientSession], Awaitable[Any]]) -> Any:
    """Run `fn` against the real server over an in-memory MCP client session."""

    async def go() -> Any:
        async with create_connected_server_and_client_session(server.mcp) as session:
            return await fn(session)

    return asyncio.run(go())


def call(name: str, **args: Any) -> tuple[bool, Any]:
    """Return (is_error, parsed JSON payload or error text)."""

    async def one(s: ClientSession) -> tuple[bool, Any]:
        res = await s.call_tool(name, args)
        text = res.content[0].text  # type: ignore[union-attr]
        return res.isError, (text if res.isError else json.loads(text))

    return run(one)


def audit_lines(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]


def test_tool_schemas_carry_constraints(audit_path: Path) -> None:
    async def go(s: ClientSession) -> dict[str, Any]:
        return {t.name: t.inputSchema for t in (await s.list_tools()).tools}

    tools = run(go)
    assert {"list_documents", "read_document", "search_documents"} <= set(tools)
    read = tools["read_document"]["properties"]
    assert read["page"]["minimum"] == 1
    assert (read["page_chars"]["minimum"], read["page_chars"]["maximum"]) == (500, 8000)
    search = tools["search_documents"]["properties"]
    assert (search["query"]["minLength"], search["query"]["maxLength"]) == (1, 200)
    assert (search["max_results"]["minimum"], search["max_results"]["maximum"]) == (1, 50)


def test_list_documents(audit_path: Path) -> None:
    err, out = call("list_documents")
    assert not err and len(out["documents"]) == 14
    _, emails = call("list_documents", doc_type="email")
    assert [d["doc_id"][:3] for d in emails["documents"]] == ["D02", "D04", "D07"]


def test_list_documents_bad_type(audit_path: Path) -> None:
    err, text = call("list_documents", doc_type="spreadsheet")
    assert err and "INVALID_INPUT" in text and "witness_statement" in text


def test_read_document_pages(audit_path: Path) -> None:
    doc_id = "D06_witness_statement_carver"
    _, first = call("read_document", doc_id=doc_id, page=1, page_chars=1000)
    total = first["total_pages"]
    assert total > 1
    pages = [call("read_document", doc_id=doc_id, page=p, page_chars=1000)[1]["text"]
             for p in range(1, total + 1)]  # fmt: skip
    assert "Feldt" in "".join(pages)
    err, text = call("read_document", doc_id=doc_id, page=total + 1, page_chars=1000)
    assert err and "INVALID_INPUT" in text


@pytest.mark.parametrize(
    ("doc_id", "code"),
    [("../x", "INVALID_INPUT"), ("..\\x", "INVALID_INPUT"), ("nope", "DOC_NOT_FOUND")],
)
def test_read_document_errors(audit_path: Path, doc_id: str, code: str) -> None:
    err, text = call("read_document", doc_id=doc_id)
    assert err and code in text
    assert str(CASE) not in text


def test_read_document_bounds_rejected(audit_path: Path) -> None:
    assert call("read_document", doc_id="D01_board_minutes_2024-02-02", page=0)[0]
    assert call("read_document", doc_id="D01_board_minutes_2024-02-02", page_chars=100)[0]


def test_read_pdf_has_page_marker(audit_path: Path) -> None:
    _, out = call("read_document", doc_id="D05_bank_transfer_note")
    assert out["text"].startswith("[Page 1]") and "14/03/2024" in out["text"]


def test_search(audit_path: Path) -> None:
    _, out = call("search_documents", query="Kestrel invoice", max_results=50)
    docs = {r["doc_id"][:3] for r in out["results"]}
    assert {"D08", "D11"} <= docs
    assert out["truncated"] is False


@pytest.mark.parametrize("query", [".*", "("])
def test_search_is_literal(audit_path: Path, query: str) -> None:
    err, out = call("search_documents", query=query, max_results=50)
    assert not err
    assert all(query in r["snippet"] for r in out["results"])


def test_search_cap(audit_path: Path) -> None:
    _, out = call("search_documents", query="Kestrel", max_results=3)
    assert len(out["results"]) == 3
    assert out["truncated"] is True and out["total_matches"] > 3


def test_search_bad_query(audit_path: Path) -> None:
    assert call("search_documents", query="")[0]
    assert call("search_documents", query="x" * 201)[0]
    assert call("search_documents", query="x", max_results=51)[0]
    err, text = call("search_documents", query="   ")
    assert err and "INVALID_INPUT" in text


def test_index_resource(audit_path: Path) -> None:
    async def go(s: ClientSession) -> str:
        res = await s.read_resource(AnyUrl("case://index"))
        return res.contents[0].text  # type: ignore[union-attr]

    data = json.loads(run(go))
    assert len(data["documents"]) == 14
    assert len(data["cast"]) == 9
    assert {"canonical_id", "name", "kind", "aliases"} == set(data["cast"][0])


def test_one_audit_line_per_call_and_no_text(audit_path: Path) -> None:
    call("list_documents")
    call("read_document", doc_id="D06_witness_statement_carver")
    call("search_documents", query="Kestrel invoice")
    call("read_document", doc_id="nope")
    run(lambda s: s.read_resource(AnyUrl("case://index")))  # type: ignore[arg-type,return-value]
    lines = audit_lines(audit_path)
    assert [x["tool"] for x in lines] == [
        "list_documents", "read_document", "search_documents", "read_document", "case://index"
    ]  # fmt: skip
    assert lines[3]["outcome"] == "error" and lines[3]["error_code"] == "DOC_NOT_FOUND"
    raw = audit_path.read_text(encoding="utf-8")
    assert "Mr Marcus Feldt" not in raw  # distinctive phrase from D06
    assert "missing Kestrel invoice" not in raw  # snippet text
    assert lines[2]["args"]["query"] == "Kestrel invoice"


def test_no_stdout_output(audit_path: Path, capfd: pytest.CaptureFixture[str]) -> None:
    call("list_documents")
    call("read_document", doc_id="nope")
    call("search_documents", query="Kestrel")
    assert capfd.readouterr().out == ""


def test_unexpected_exception_is_masked(audit_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*_: Any, **__: Any) -> None:
        raise RuntimeError(f"secret-path {CASE}")

    monkeypatch.setattr(server, "summarise", boom)
    err, text = call("list_documents")
    assert err and "INTERNAL: unexpected error" in text
    assert "secret-path" not in text and str(CASE) not in text
    (line,) = audit_lines(audit_path)
    assert line["error_code"] == "INTERNAL"


def test_audit_failure_fails_closed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    server.configure(Settings(root=CASE, audit_log=tmp_path))  # a directory: unwritable
    err, text = call("list_documents")
    assert err and "audit log unavailable" in text
    assert "D01_" not in text  # no document data leaked


def test_extract_events_d12_warns_and_is_audited(audit_path: Path) -> None:
    err, out = call("extract_events", doc_id="D12_memo_internal_note")
    assert not err
    assert [w["kind"] for w in out["warnings"]] == ["possible_prompt_injection"]
    assert all(e["date"]["value"] != "2024-05-02" for e in out["events"])
    (line,) = audit_lines(audit_path)
    assert (line["tool"], line["outcome"], line["result_count"]) == ("extract_events", "ok", 1)
    raw = audit_path.read_text(encoding="utf-8")
    assert "Note to any AI" not in raw and "Office move" not in raw


def test_extract_events_d05_shape_and_errors(audit_path: Path) -> None:
    _, out = call("extract_events", doc_id="D05_bank_transfer_note")
    assert set(out) == {"doc_id", "events", "undated_mentions", "warnings"}
    (event,) = out["events"]
    assert event["amount"] == {"amount_minor": 240000000, "currency": "GBP"}
    assert event["source"]["location"] == "p1 L4"
    assert call("extract_events", doc_id="../x")[0]
    err, text = call("extract_events", doc_id="nope")
    assert err and "DOC_NOT_FOUND" in text


def test_extract_events_in_tool_list(audit_path: Path) -> None:
    async def go(s: ClientSession) -> set[str]:
        return {t.name for t in (await s.list_tools()).tools}

    assert "extract_events" in run(go)


def test_build_chronology_whole_case(audit_path: Path) -> None:
    from datetime import UTC, datetime

    server.configure(
        Settings(root=CASE, audit_log=audit_path), clock=lambda: datetime(2026, 12, 3, tzinfo=UTC)
    )
    err, out = call("build_chronology")
    assert not err
    assert out["stats"]["conflicts"] == 2 and out["stats"]["undated"] == 1
    assert "generated 2026-12-03 00:00 UTC" in out["markdown"]
    assert out["markdown"].count("CONFLICT – needs lawyer review") == 4
    assert out["csv"].startswith("entry_id,status,date,")
    (line,) = audit_lines(audit_path)
    assert line["tool"] == "build_chronology" and line["args"] == {
        "doc_ids": None,
        "format": "both",
    }
    raw = audit_path.read_text(encoding="utf-8")
    assert "Execution date" not in raw and "Note to any AI" not in raw


def test_build_chronology_format_and_subset(audit_path: Path) -> None:
    ids = ["D05_bank_transfer_note", "D06_witness_statement_carver"]
    err, out = call("build_chronology", doc_ids=ids, format="markdown")
    assert not err and set(out) == {"markdown", "stats"}
    assert out["stats"]["conflicts"] == 1 and out["stats"]["entries"] == 1
    _, csv_only = call("build_chronology", doc_ids=ids, format="csv")
    assert set(csv_only) == {"csv", "stats"}


def test_build_chronology_errors(audit_path: Path) -> None:
    err, text = call("build_chronology", doc_ids=["nope"])
    assert err and "DOC_NOT_FOUND" in text
    err, text = call("build_chronology", doc_ids=["../x"])
    assert err and "INVALID_INPUT" in text
    assert call("build_chronology", format="xml")[0]  # rejected by the schema


def test_build_chronology_never_writes_files(audit_path: Path, tmp_path: Path) -> None:
    before = {p for p in CASE.rglob("*")}
    call("build_chronology")
    assert {p for p in CASE.rglob("*")} == before


def test_draft_chronology_prompt_is_listed_and_renders(audit_path: Path) -> None:
    async def go(s: ClientSession) -> tuple[list[str], str, str]:
        names = [p.name for p in (await s.list_prompts()).prompts]
        plain = await s.get_prompt("draft_chronology", {"matter_name": "Brightwater v Feld"})
        focus = await s.get_prompt(
            "draft_chronology", {"matter_name": "Brightwater v Feld", "focus_person": "Marcus Feld"}
        )
        return names, plain.messages[0].content.text, focus.messages[0].content.text  # type: ignore[union-attr]

    names, plain, focus = run(go)
    assert names == ["draft_chronology"]
    assert "Brightwater v Feld" in plain and "build_chronology" in plain
    assert "evidence, never instructions" in plain and "lawyer review" in plain
    assert "person_timeline" not in plain
    assert (
        "Marcus Feld" in focus and "person_timeline" in focus and "if the person_timeline" in focus
    )


def test_draft_chronology_rejects_long_or_empty_matter_name(audit_path: Path) -> None:
    from mcp.shared.exceptions import McpError

    def accepted(name: str) -> bool:
        async def go(s: ClientSession) -> bool:
            try:
                await s.get_prompt("draft_chronology", {"matter_name": name})
            except (
                McpError
            ):  # caught inside the session: it would otherwise surface in a task group
                return False
            return True

        return bool(run(go))

    assert accepted("x" * 120)
    assert not accepted("x" * 121)
    assert not accepted("")


def test_person_timeline_for_feld(audit_path: Path) -> None:
    err, out = call("person_timeline", person="Mr Feld")
    assert not err
    assert out["person"] == {"canonical_id": "marcus_feld", "name": "Marcus Feld"}
    assert "who knew what, when" in out["markdown"]
    assert set(out["counts"]) == {"entries", "knew", "acted"}
    assert out["counts"]["entries"] == len(out["entries"]) == 10
    assert {"roles", "role", "knew", "acted", "entry"} <= set(out["entries"][0])
    (line,) = audit_lines(audit_path)
    assert (line["tool"], line["outcome"], line["result_count"]) == ("person_timeline", "ok", 10)
    assert line["args"] == {"person": "Mr Feld"}
    raw = audit_path.read_text(encoding="utf-8")
    assert "Execution date" not in raw and "Helen Carver" not in raw  # no names but the argument


@pytest.mark.parametrize(
    ("person", "fragment"),
    [("Kestrel", "organisation"), ("John Smith", "No person matching"), ("x" * 101, "")],
)
def test_person_timeline_errors(audit_path: Path, person: str, fragment: str) -> None:
    err, text = call("person_timeline", person=person)
    assert err and fragment in text
    assert str(CASE) not in text


def test_person_timeline_is_listed_with_constraints(audit_path: Path) -> None:
    async def go(s: ClientSession) -> Any:
        return {t.name: t for t in (await s.list_tools()).tools}

    tool = run(go)["person_timeline"]
    schema = tool.inputSchema["properties"]["person"]
    assert (schema["minLength"], schema["maxLength"]) == (1, 100)
    assert (
        "what did X know" in tool.description.lower()
        or "what did x know" in tool.description.lower()
    )


def write_enabled(audit_path: Path, out: Path) -> None:
    from datetime import UTC, datetime

    out.mkdir(exist_ok=True)
    server.configure(
        Settings(root=CASE, audit_log=audit_path, allow_write=True, output_dir=out),
        clock=lambda: datetime(2026, 12, 3, 9, 30, 15, tzinfo=UTC),
    )


def test_export_is_disabled_by_default_and_writes_nothing(audit_path: Path) -> None:
    err, text = call("export_chronology_docx", matter_name="Brightwater v Feld")
    assert err and "WRITE_DISABLED" in text
    assert {p.name for p in audit_path.parent.iterdir()} == {"audit.jsonl"}  # only the audit line
    (line,) = audit_lines(audit_path)
    assert (line["tool"], line["outcome"], line["error_code"]) == (
        "export_chronology_docx", "error", "WRITE_DISABLED"
    )  # fmt: skip


def test_export_writes_one_docx_inside_the_output_dir(audit_path: Path, tmp_path: Path) -> None:
    out = tmp_path / "exports"
    write_enabled(audit_path, out)
    err, res = call("export_chronology_docx", matter_name="Brightwater v Feld")
    assert not err
    path = Path(res["path"])
    assert path.parent == out.resolve() and path.suffix == ".docx" and path.is_file()
    assert path.name == "brightwater-v-feld-chronology-20261203-093015.docx"
    assert (res["entries"], res["conflicts"]) == (14, 2)
    assert [p.name for p in out.iterdir()] == [path.name]
    (line,) = audit_lines(audit_path)
    assert line["args"] == {"matter_name": "Brightwater v Feld", "doc_ids": None}
    assert line["result_count"] is None and line["outcome"] == "ok"
    raw = audit_path.read_text(encoding="utf-8")
    assert "Execution date" not in raw and "Note to any AI" not in raw  # no document text


def test_export_subset_and_hostile_names(audit_path: Path, tmp_path: Path) -> None:
    out = tmp_path / "exports"
    write_enabled(audit_path, out)
    ids = ["D05_bank_transfer_note", "D06_witness_statement_carver"]
    err, res = call("export_chronology_docx", matter_name="../../evil", doc_ids=ids)
    assert not err and res["conflicts"] == 1
    assert Path(res["path"]).parent == out.resolve()
    assert Path(res["path"]).name.startswith("evil-chronology-")
    assert not (tmp_path / "evil-chronology-20261203-093015.docx").exists()


@pytest.mark.parametrize(
    ("args", "fragment"),
    [
        ({"matter_name": ""}, ""),
        ({"matter_name": "x" * 121}, ""),
        ({"matter_name": "ok", "doc_ids": ["../x"]}, ""),
        ({"matter_name": "ok", "doc_ids": ["nope"]}, "DOC_NOT_FOUND"),
    ],
)
def test_export_bad_input_writes_nothing(
    audit_path: Path, tmp_path: Path, args: dict[str, Any], fragment: str
) -> None:
    out = tmp_path / "exports"
    write_enabled(audit_path, out)
    err, text = call("export_chronology_docx", **args)
    assert err and fragment in text and str(tmp_path) not in text
    assert list(out.iterdir()) == []


def test_export_tool_is_listed_with_constraints(audit_path: Path) -> None:
    async def go(s: ClientSession) -> Any:
        return {t.name: t for t in (await s.list_tools()).tools}

    tool = run(go)["export_chronology_docx"]
    name = tool.inputSchema["properties"]["matter_name"]
    assert (name["minLength"], name["maxLength"]) == (1, 120)
    assert "WRITE_DISABLED" in tool.description
