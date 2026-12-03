from datetime import date

import pytest
from pydantic import TypeAdapter, ValidationError

from case_chronology.domain.models import ChronologyEntry, DocId, EventDate, Money, SourceRef

doc_id_adapter: TypeAdapter[str] = TypeAdapter(DocId)


@pytest.mark.parametrize("bad", ["../x", "a/b", "a\\b", "", "a" * 65, ".hidden"])
def test_doc_id_rejects(bad: str) -> None:
    with pytest.raises(ValidationError):
        doc_id_adapter.validate_python(bad)


def test_doc_id_accepts() -> None:
    assert doc_id_adapter.validate_python("D05_bank_note") == "D05_bank_note"
    assert doc_id_adapter.validate_python("a" * 64)


@pytest.mark.parametrize("amount", [1.5, 10.0, -1])
def test_money_rejects_bad_amounts(amount: object) -> None:
    with pytest.raises(ValidationError):
        Money(amount_minor=amount, currency="GBP")  # type: ignore[arg-type]


@pytest.mark.parametrize("cur", ["gbp", "GB", "GBPP"])
def test_money_rejects_bad_currency(cur: str) -> None:
    with pytest.raises(ValidationError):
        Money(amount_minor=100, currency=cur)


def test_money_ok() -> None:
    assert Money(amount_minor=0, currency="GBP").amount_minor == 0


def test_source_ref_quote_limit() -> None:
    SourceRef(doc_id="D1", location="L1", quote="x" * 300)
    with pytest.raises(ValidationError):
        SourceRef(doc_id="D1", location="L1", quote="x" * 301)


def test_event_date_unknown_with_value_fails() -> None:
    with pytest.raises(ValidationError):
        EventDate(value=date(2024, 3, 14), precision="unknown", raw="x")


def test_event_date_known_without_value_fails() -> None:
    with pytest.raises(ValidationError):
        EventDate(value=None, precision="day", raw="x")


def test_event_date_ok() -> None:
    d = EventDate(value=None, precision="unknown", raw="last week", resolved_from="none")
    assert d.ambiguous is False


def test_chronology_entry_requires_a_version() -> None:
    with pytest.raises(ValidationError):
        ChronologyEntry(entry_id="E1", status="OK", sort_date=None, versions=[])


def test_cast_rejects_duplicate_ids() -> None:
    from case_chronology.domain.models import Cast, CastMember

    m = CastMember(canonical_id="a", name="A", kind="person")
    with pytest.raises(ValidationError, match="duplicate canonical_id"):
        Cast(members=[m, m])


def test_cast_rejects_colliding_aliases_case_insensitively() -> None:
    from case_chronology.domain.models import Cast, CastMember

    a = CastMember(canonical_id="a", name="A", kind="person", aliases=["MF"])
    b = CastMember(canonical_id="b", name="B", kind="person", aliases=["mf"])
    with pytest.raises(ValidationError, match="more than one member"):
        Cast(members=[a, b])
