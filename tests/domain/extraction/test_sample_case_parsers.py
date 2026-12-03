"""Run every parser over every sample document: no crashes, same answer twice."""

from pathlib import Path

import pytest

from case_chronology.config import Settings
from case_chronology.domain.extraction.actors import find_actors
from case_chronology.domain.extraction.amounts import find_amounts
from case_chronology.domain.extraction.dates import find_dates, find_relative
from case_chronology.infra.cast_loader import load_cast
from case_chronology.infra.store import LocalDocumentSource

CASE = Path(__file__).resolve().parents[3] / "sample_case"
SOURCE = LocalDocumentSource(Settings(root=CASE))
CAST = load_cast(CASE)


def _run(text: str) -> tuple[object, ...]:
    return (
        find_dates(text, "DMY"),
        find_dates(text, "MDY"),
        find_relative(text),
        find_amounts(text),
        find_actors(text, CAST, 88),
    )


@pytest.mark.parametrize("doc_id", SOURCE.list_ids())
def test_parsers_run_and_are_deterministic(doc_id: str) -> None:
    text = "\n".join(SOURCE.get(doc_id).pages)
    assert _run(text) == _run(text)


def _text(prefix: str) -> str:
    (doc_id,) = [i for i in SOURCE.list_ids() if i.startswith(prefix)]
    return "\n".join(SOURCE.get(doc_id).pages)


def test_key_facts_from_sample_documents() -> None:
    d05 = _text("D05")
    assert [m.event_date.value.isoformat() for m in find_dates(d05) if m.event_date.value] == [
        "2024-03-14",
        "2024-03-14",
    ]
    assert find_amounts(d05)[0].money.amount_minor == 240_000_000
    d06 = _text("D06")
    assert any(m.event_date.approximate for m in find_dates(d06))
    assert "marcus_feld" in {a.canonical_id for a in find_actors(d06, CAST, 88)}
    assert find_dates(_text("D07")) == []
    assert [m.raw for m in find_relative(_text("D07"))] == ["last week"]
    d08 = find_dates(_text("D08"))
    assert d08[0].event_date.ambiguous
