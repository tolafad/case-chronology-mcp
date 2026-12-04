"""The audit sample is real server output, and it must never hold document text (ADR-005)."""

import json
from pathlib import Path

import pytest
from audit_sample import WINDOW, find_leaks
from audit_sample import main as audit_main

from case_chronology.config import Settings
from case_chronology.infra.store import LocalDocumentSource

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "evidence" / "audit-sample.jsonl"
FIELDS = {"ts", "tool", "client", "args", "outcome", "duration_ms", "result_count", "error_code"}


def sample_texts() -> list[str]:
    source = LocalDocumentSource(Settings(root=ROOT / "sample_case"))  # type: ignore[call-arg]
    return ["\n".join(source.get(i).pages) for i in source.list_ids()]


def lines_of(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines()


def test_script_writes_a_sample_with_the_expected_calls(tmp_path: Path) -> None:
    out = tmp_path / "audit-sample.jsonl"
    assert audit_main(["--out", str(out)]) == 0
    rows = [json.loads(line) for line in lines_of(out)]
    assert all(set(r) == FIELDS for r in rows)
    assert {r["tool"] for r in rows} >= {
        "list_documents", "read_document", "search_documents", "extract_events",
        "build_chronology", "person_timeline", "export_chronology_docx", "case://index",
    }  # fmt: skip
    assert {r["error_code"] for r in rows} == {
        None, "INVALID_INPUT", "DOC_NOT_FOUND", "WRITE_DISABLED",
    }  # fmt: skip
    assert find_leaks(lines_of(out), sample_texts()) == []


def test_script_fails_when_an_audit_line_contains_document_text() -> None:
    texts = sample_texts()
    quote = " ".join(texts[0].split())[40 : 40 + WINDOW]  # exactly WINDOW characters of a document
    line = json.dumps({"tool": "search_documents", "args": {"query": quote}}, ensure_ascii=False)
    assert [n for n, _ in find_leaks([line], texts)] == [1]


def test_short_overlaps_are_not_leaks() -> None:
    # 20 characters is the allowed limit ("longer than 20" is the rule); ordinary words must pass.
    texts = ["Execution date: 14/03/2024 for the transfer"]
    twenty, twenty_one = "Execution date: 14/0", "Execution date: 14/03"
    assert (len(twenty), len(twenty_one)) == (20, WINDOW)
    assert find_leaks([f'{{"query":"{twenty}"}}'], texts) == []
    assert find_leaks([f'{{"query":"{twenty_one}"}}'], texts) != []


def test_leak_check_ignores_case_and_line_wrapping() -> None:
    texts = ["The Board approved the\nKestrel agreement"]
    assert find_leaks(['{"q":"the board APPROVED the kestrel agreement"}'], texts) != []


def test_a_leak_stops_the_script_and_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import audit_sample

    monkeypatch.setattr(audit_sample, "find_leaks", lambda lines, texts: [(1, "text")])
    out = tmp_path / "out.jsonl"
    assert audit_sample.main(["--out", str(out)]) == 1
    assert not out.exists()


def test_committed_sample_has_no_document_text() -> None:
    lines = lines_of(SAMPLE)
    assert len(lines) >= 8
    assert find_leaks(lines, sample_texts()) == []
    assert all(set(json.loads(line)) == FIELDS for line in lines)
