"""The page, its static files and headers, and the rows endpoint against the real server."""

import re
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from workbench.app import STATIC_DIR, app, get_client

SAMPLE = Path(__file__).resolve().parents[2] / "sample_case"
CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
    "img-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
)


@pytest.fixture(scope="module")
def client(tmp_path_factory: pytest.TempPathFactory) -> Iterator[TestClient]:
    with pytest.MonkeyPatch.context() as env:
        env.setenv("CASE_ROOT", str(SAMPLE))
        env.setenv("CASE_AUDIT_LOG", str(tmp_path_factory.mktemp("page") / "audit.jsonl"))
        with TestClient(app, base_url="http://127.0.0.1") as c:
            yield c


def assert_security_headers(headers: object) -> None:
    got = dict(headers)  # type: ignore[call-overload]
    assert got["content-security-policy"] == CSP
    assert got["x-content-type-options"] == "nosniff"
    assert got["referrer-policy"] == "no-referrer"
    assert got["cache-control"] == "no-store"


@pytest.mark.parametrize("method", ["GET", "HEAD"])
def test_page_is_html_with_the_headers(client: TestClient, method: str) -> None:
    res = client.request(method, "/")
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/html")
    assert_security_headers(res.headers)
    if method == "GET":
        assert "Draft — requires lawyer review" in res.text


@pytest.mark.parametrize("url", ["/static/app.js", "/static/app.css", "/documents", "/nope"])
def test_every_response_has_the_headers(client: TestClient, url: str) -> None:
    assert_security_headers(client.get(url).headers)


@pytest.mark.parametrize(
    ("url", "media_type"),
    [("/static/app.js", "text/javascript"), ("/static/app.css", "text/css")],
)
def test_static_content_types_work_with_nosniff(
    client: TestClient, url: str, media_type: str
) -> None:
    assert client.get(url).headers["content-type"].startswith(media_type)


def test_refusals_have_the_headers_too() -> None:
    evil = TestClient(app, base_url="http://evil.example").get("/")
    assert evil.status_code == 400
    assert_security_headers(evil.headers)


def test_html_has_no_inline_code_or_external_urls() -> None:
    page = (STATIC_DIR / "index.html").read_text("utf-8")
    scripts = re.findall(r"<script\b[^>]*>", page)
    assert scripts and all("src=" in s for s in scripts)
    assert not re.search(r"<style\b|\sstyle=|\son\w+=", page)
    assert "http://" not in page and "https://" not in page


def test_script_and_style_use_no_dangerous_sinks_or_external_urls() -> None:
    for path in STATIC_DIR.iterdir():
        text = path.read_text("utf-8")
        assert "http://" not in text and "https://" not in text, path.name
        if path.suffix == ".js":
            for sink in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("):
                assert sink not in text, sink


@pytest.mark.parametrize(
    "url",
    [
        "/static/../app.py",
        "/static/%2e%2e/app.py",
        "/static/..%2fapp.py",
        "/static/%2e%2e%2fconfig.py",
        "/static/..%5capp.py",
        "/static/",
    ],
)
def test_static_never_reads_outside_its_folder(client: TestClient, url: str) -> None:
    res = client.get(url)
    assert res.status_code == 404
    assert "import" not in res.text


def test_the_documents_the_page_lists(client: TestClient) -> None:
    documents = client.get("/documents").json()["documents"]
    assert len(documents) == 14
    assert all({"doc_id", "doc_type", "title"} <= set(d) for d in documents)


def test_rows_keep_conflicts_undated_ambiguous_and_flagged(client: TestClient) -> None:
    body = client.post("/chronology/rows").json()
    entries = body["entries"]
    conflicts = sorted(
        sorted({v["source"]["doc_id"][:3] for v in e["versions"]})
        for e in entries
        if e["status"] == "CONFLICT"
    )
    assert conflicts == [["D05", "D06"], ["D13", "D14"]]
    assert len(entries) == body["stats"]["entries"]
    versions = [v for e in entries for v in e["versions"]]
    undated = [v for v in versions if v["source"]["doc_id"].startswith("D07")]
    assert undated and all(v["date"] is None for v in undated)
    assert any(v["ambiguous"] and v["source"]["doc_id"].startswith("D08") for v in versions)
    assert "relative date" in body["undated_text"]  # phrases the CSV does not carry
    assert "[D12 " in body["flagged_text"] and "2 May 2024" in body["flagged_text"]
    assert "D12: D12_memo_internal_note" in body["source_key"]


def test_unreadable_tool_output_is_502() -> None:
    class Odd:
        async def call(self, *_: object) -> dict[str, object]:
            return {"stats": {}, "markdown": "SECRET", "csv": "SECRET,columns\r\n"}

    app.dependency_overrides[get_client] = Odd
    try:
        res = TestClient(app, base_url="http://127.0.0.1").post("/chronology/rows")
    finally:
        app.dependency_overrides.clear()
    assert res.status_code == 502 and "SECRET" not in res.text
