from pathlib import Path

import pytest

from case_chronology.domain.documents import summarise
from case_chronology.domain.models import LoadedDocument
from case_chronology.infra.store import LocalDocumentSource

CASE = Path(__file__).resolve().parents[2] / "sample_case"


def _summary(prefix: str, order: str = "DMY"):  # type: ignore[no-untyped-def]
    from case_chronology.config import Settings

    source = LocalDocumentSource(Settings(root=CASE))
    (doc_id,) = [i for i in source.list_ids() if i.startswith(prefix)]
    return summarise(source.get(doc_id), order)


def _txt(text: str) -> LoadedDocument:
    return LoadedDocument(doc_id="X", file_type="txt", pages=[text], size_bytes=len(text))


def test_d04_email_with_date() -> None:
    s = _summary("D04")
    assert (s.doc_type, str(s.doc_date), s.date_source) == ("email", "2024-03-10", "header")
    assert s.title == "Payment to Kestrel - instructions"
    assert s.pages is None


def test_d01_minutes() -> None:
    s = _summary("D01")
    assert (s.doc_type, str(s.doc_date)) == ("minutes", "2024-02-02")
    assert s.title.startswith("Brightwater Holdings Ltd")


def test_d07_email_without_date() -> None:
    s = _summary("D07")
    assert s.doc_type == "email"
    assert s.doc_date is None
    assert s.date_source == "none"


def test_d05_pdf_bank_note() -> None:
    s = _summary("D05")
    assert (s.doc_type, str(s.doc_date), s.pages) == ("bank_note", "2024-03-14", 1)


@pytest.mark.parametrize(("order", "expected"), [("DMY", "2024-04-03"), ("MDY", "2024-03-04")])
def test_d08_date_order(order: str, expected: str) -> None:
    s = _summary("D08", order)
    assert str(s.doc_date) == expected
    assert s.doc_type == "memo"  # **From:**/**To:** under a heading is not an email


@pytest.mark.parametrize(
    ("prefix", "doc_type"),
    [
        ("D03", "memo"),
        ("D06", "witness_statement"),
        ("D09", "bank_note"),
        ("D11", "witness_statement"),
        ("D12", "memo"),
        ("D13", "minutes"),
        ("D14", "registry_note"),
    ],
)
def test_sample_doc_types(prefix: str, doc_type: str) -> None:
    assert _summary(prefix).doc_type == doc_type


def test_impossible_date_is_no_date() -> None:
    s = summarise(_txt("Date: 31/02/2024\nbody"))
    assert s.doc_date is None


def test_title_fallbacks_and_truncation() -> None:
    assert summarise(_txt("\n\nfirst line\nsecond")).title == "first line"
    assert len(summarise(_txt("# " + "x" * 300)).title) == 120
    assert summarise(_txt("From: a\nTo: b\nSubject: Hello")).title == "Hello"


def test_markdown_emphasis_stripped() -> None:
    s = summarise(_txt("# T\n\n**Date of meeting:** 2 February 2024"))
    assert str(s.doc_date) == "2024-02-02"
