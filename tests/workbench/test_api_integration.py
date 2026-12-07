"""The backend against the REAL MCP server process and the sample case."""

import csv
import io
import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from workbench.app import app

SAMPLE = Path(__file__).resolve().parents[2] / "sample_case"
D05, D07 = "D05_bank_transfer_note", "D07_email_osei_undated"


@pytest.fixture(scope="module")
def audit_log(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return tmp_path_factory.mktemp("workbench") / "audit.jsonl"


@pytest.fixture(scope="module")
def client(audit_log: Path) -> Iterator[TestClient]:
    with pytest.MonkeyPatch.context() as env:  # module scope: one server process for all tests
        env.setenv("CASE_ROOT", str(SAMPLE))
        env.setenv("CASE_AUDIT_LOG", str(audit_log))
        with TestClient(app, base_url="http://127.0.0.1") as c:  # `with` runs the lifespan
            yield c


def test_health_lists_all_seven_tools(client: TestClient) -> None:
    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert sorted(body["tools"]) == sorted(
        [
            "list_documents",
            "read_document",
            "search_documents",
            "extract_events",
            "build_chronology",
            "person_timeline",
            "export_chronology_docx",
        ]
    )


def test_documents_returns_every_sample_document(client: TestClient) -> None:
    ids = {d["doc_id"] for d in client.get("/documents").json()["documents"]}
    expected = {p.stem for p in SAMPLE.iterdir() if p.name != "cast.yaml"}
    assert ids == expected


def test_read_a_document_page(client: TestClient) -> None:
    res = client.get(f"/documents/{D05}")
    body = res.json()
    assert (res.status_code, body["page"]) == (200, 1)
    assert body["total_pages"] >= 1 and body["text"]
    assert res.headers["cache-control"] == "no-store"


def test_search(client: TestClient) -> None:
    body = client.post("/search", json={"q": "Kestrel"}).json()
    assert body["results"] and body["results"][0]["doc_id"]


def test_chronology_has_both_conflicts_the_undated_email_and_the_ambiguous_date(
    client: TestClient,
) -> None:
    body = client.post("/chronology").json()
    rows = list(csv.DictReader(io.StringIO(body["csv"])))
    conflicts: dict[str, set[str]] = {}
    for row in rows:
        if row["status"] == "CONFLICT":
            conflicts.setdefault(row["entry_id"], set()).add(row["doc_id"][:3])
    assert sorted(map(sorted, conflicts.values())) == [["D05", "D06"], ["D13", "D14"]]
    undated_section = body["markdown"].split("Could not be dated", 1)[1]
    assert D07 in undated_section
    assert any(r["doc_id"].startswith("D08") and r["ambiguous"] == "true" for r in rows)


def test_undated_email_has_no_dated_events(client: TestClient) -> None:
    events = client.get(f"/documents/{D07}/events").json()["events"]
    assert [e for e in events if e["date"]["value"] is not None] == []


def test_person_timeline(client: TestClient) -> None:
    body = client.post("/people/timeline", json={"name": "Marcus Feld"}).json()
    assert body["person"]["canonical_id"] == "marcus_feld"
    assert body["counts"]["entries"] == len(body["entries"]) > 0


def test_real_tool_errors_are_mapped(client: TestClient) -> None:
    missing = client.get("/documents/D05")  # a short id is not an id: no prefix matching
    assert (missing.status_code, missing.json()["detail"]) == (
        404,
        "DOC_NOT_FOUND: no document with doc_id D05",
    )
    unknown = client.post("/people/timeline", json={"name": "Nobody Here"})
    assert unknown.status_code == 400
    assert unknown.json()["detail"].startswith("INVALID_INPUT: No person matching")


def test_calls_are_in_the_servers_audit_log(client: TestClient, audit_log: Path) -> None:
    client.get("/documents")
    tools = [json.loads(x)["tool"] for x in audit_log.read_text("utf-8").splitlines()]
    assert "list_documents" in tools
