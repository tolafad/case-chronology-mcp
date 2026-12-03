import pytest

from case_chronology.domain.errors import CaseError
from case_chronology.domain.models import LoadedDocument
from case_chronology.domain.search import search


def _doc(doc_id: str, *pages: str, kind: str = "txt") -> LoadedDocument:
    return LoadedDocument.model_validate(
        {"doc_id": doc_id, "file_type": kind, "pages": list(pages), "size_bytes": 1}
    )


def test_all_terms_required_case_insensitive() -> None:
    d = _doc("A", "Kestrel invoice missing\nKestrel only\nINVOICE only")
    out = search([d], "kestrel INVOICE", 10)
    assert [(h.line, h.snippet) for h in out.results] == [("L1", "Kestrel invoice missing")]


def test_terms_are_literal_not_regex() -> None:
    d = _doc("A", "price (GBP) .* here\nplain line")
    assert [h.line for h in search([d], ".*", 10).results] == ["L1"]
    assert [h.line for h in search([d], "(", 10).results] == ["L1"]


def test_sorted_by_doc_then_line_and_pdf_label() -> None:
    b = _doc("B", "x\nfoo")
    a = _doc("A", "foo", "bar\nfoo", kind="pdf")
    labels = [(h.doc_id, h.line) for h in search([b, a], "foo", 10).results]
    assert labels == [("A", "p1 L1"), ("A", "p2 L2"), ("B", "L2")]


def test_cap_and_truncated() -> None:
    d = _doc("A", "\n".join(["hit"] * 5))
    out = search([d], "hit", 2)
    assert (len(out.results), out.total_matches, out.truncated) == (2, 5, True)
    assert search([d], "hit", 5).truncated is False


def test_long_line_snippet_centred_with_ellipses() -> None:
    line = "a" * 300 + " NEEDLE " + "b" * 300
    (hit,) = search([_doc("A", line)], "needle", 10).results
    assert "NEEDLE" in hit.snippet
    assert hit.snippet.startswith("…") and hit.snippet.endswith("…")
    assert len(hit.snippet) <= 162


def test_long_line_match_at_start_has_no_leading_ellipsis() -> None:
    (hit,) = search([_doc("A", "needle " + "b" * 400)], "needle", 10).results
    assert not hit.snippet.startswith("…") and hit.snippet.endswith("…")


def test_blank_query_rejected() -> None:
    with pytest.raises(CaseError):
        search([], "   ", 10)
