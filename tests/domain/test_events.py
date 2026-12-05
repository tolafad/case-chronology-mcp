"""One expectation per sample document (see evals/TRAPS.md). No document-specific code paths."""

from datetime import date
from pathlib import Path

import pytest

from case_chronology.config import Settings
from case_chronology.domain.extraction.events import extract, format_money, verify_quote
from case_chronology.domain.models import Event, ExtractionResult, LoadedDocument, Money
from case_chronology.infra.cast_loader import load_cast
from case_chronology.infra.store import LocalDocumentSource

CASE = Path(__file__).resolve().parents[2] / "sample_case"
SOURCE = LocalDocumentSource(Settings(root=CASE))
CAST = load_cast(CASE)


def doc(prefix: str) -> LoadedDocument:
    (doc_id,) = [i for i in SOURCE.list_ids() if i.startswith(prefix)]
    return SOURCE.get(doc_id)


def run(prefix: str, order: str = "DMY") -> ExtractionResult:
    return extract(doc(prefix), CAST, order, 88)


def kinds(result: ExtractionResult) -> list[tuple[str, date | None]]:
    return [(e.event_type, e.date.value) for e in result.events]


def people(event: Event) -> set[str]:
    return {a.canonical_id for a in event.actors if a.canonical_id}


def roles(event: Event, role: str) -> set[str]:
    return {a.canonical_id for a in event.actors if a.role == role and a.canonical_id}


def test_d01() -> None:
    r = run("D01")
    assert kinds(r) == [("MEETING", date(2024, 2, 2))]
    assert {"marcus_feld", "priya_raman", "helen_carver"} <= people(r.events[0])


def test_d02() -> None:
    r = run("D02")
    assert kinds(r) == [("COMMUNICATION", date(2024, 2, 5)), ("MEETING", date(2024, 2, 2))]
    comm, meeting = r.events
    assert roles(comm, "sender") == {"priya_raman"} and roles(comm, "recipient") == {"marcus_feld"}
    assert {"priya_raman", "marcus_feld"} <= people(meeting)
    assert {u.raw for u in r.undated_mentions} == {"next month"}


def test_d03() -> None:
    r = run("D03")
    assert kinds(r) == [("AGREEMENT", date(2024, 2, 12))]
    assert {"marcus_feld", "daniel_osei"} <= people(r.events[0])


def test_d04() -> None:
    r = run("D04")
    assert kinds(r) == [("COMMUNICATION", date(2024, 3, 10))]  # no TRANSFER event
    e = r.events[0]
    assert roles(e, "sender") == {"priya_raman"}
    assert roles(e, "recipient") == {"marcus_feld", "helen_carver"}
    assert {u.raw for u in r.undated_mentions} >= {"this morning", "yesterday"}


def test_d05_exactly_one_transfer_without_the_charge() -> None:
    r = run("D05")
    assert kinds(r) == [("TRANSFER", date(2024, 3, 14))]
    e = r.events[0]
    assert e.amount == Money(amount_minor=240_000_000, currency="GBP")
    assert {"brightwater", "kestrel"} <= people(e)
    assert e.source.location == "p1 L4"
    assert e.description == (
        "Payment of GBP 2,400,000.00 from Brightwater Holdings Ltd to Kestrel Trading Ltd (BVI)"
    )


def test_d06_approximate_transfer_and_misspelt_name() -> None:
    r = run("D06")
    assert kinds(r) == [("TRANSFER", date(2024, 3, 21))]
    e = r.events[0]
    assert e.date.approximate and e.date.raw == "on or around 21 March 2024"
    assert e.amount == Money(amount_minor=240_000_000, currency="GBP")
    assert "marcus_feld" in people(e)
    assert {"Some days later", "A few weeks later"} <= {u.raw for u in r.undated_mentions}


def test_d07_undated_email() -> None:
    r = run("D07")
    assert len(r.events) == 1
    e = r.events[0]
    assert (e.event_type, e.date.value, e.date.precision) == ("COMMUNICATION", None, "unknown")
    assert e.date.resolved_from == "none"
    assert roles(e, "sender") == {"daniel_osei"} and roles(e, "recipient") == {"marcus_feld"}
    assert [u.raw for u in r.undated_mentions] == ["last week"]


@pytest.mark.parametrize(
    ("order", "expected"), [("DMY", date(2024, 4, 3)), ("MDY", date(2024, 3, 4))]
)
def test_d08_ambiguous(order: str, expected: date) -> None:
    r = run("D08", order)
    assert kinds(r) == [("COMMUNICATION", expected)]
    assert r.events[0].date.ambiguous


@pytest.mark.parametrize(("prefix", "when"), [("D09", date(2024, 3, 1)), ("D10", date(2024, 4, 1))])
def test_retainers(prefix: str, when: date) -> None:
    r = run(prefix)
    assert kinds(r) == [("TRANSFER", when)]
    assert r.events[0].amount == Money(amount_minor=5_000_000, currency="GBP")


def test_d11() -> None:
    r = run("D11")
    assert kinds(r) == [("COMMUNICATION", date(2024, 4, 20))]
    assert "marcus_feld" in people(r.events[0])


def test_d11_names_the_witness_as_the_sender_of_the_email() -> None:
    (event,) = run("D11").events
    assert event.description == "Email by Tomasz Wren"
    wren = next(a for a in event.actors if a.canonical_id == "tomasz_wren")
    assert wren.role == "actor"  # "I sent him an email": the declarant did it
    assert "marcus_feld" in people(event)  # still named elsewhere in the paragraph


def _statement(body: str, witness: str = "Tomasz Wren") -> ExtractionResult:
    text = f"# Witness Statement\n\n**Witness:** {witness}, auditor\n\n{body}\n"
    loaded = LoadedDocument.model_validate(
        {"doc_id": "S1", "file_type": "md", "pages": [text], "size_bytes": len(text)}
    )
    return extract(loaded, CAST, "DMY", 88)


def test_first_person_is_not_resolved_without_a_witness_line() -> None:
    text = "# Note\n\nOn 20 April 2024 I sent him an email about the invoice.\n"
    loaded = LoadedDocument.model_validate(
        {"doc_id": "S2", "file_type": "md", "pages": [text], "size_bytes": len(text)}
    )
    (event,) = extract(loaded, CAST, "DMY", 88).events
    assert event.description == "Email"  # nobody is invented as the sender
    assert not event.actors


def test_an_unknown_witness_is_not_invented_as_an_actor() -> None:
    (event,) = _statement(
        "On 20 April 2024 I sent him an email about the invoice.", witness="Zed Nobody"
    ).events
    assert event.description == "Email"
    assert not event.actors


def test_declarant_named_after_the_keyword_is_only_mentioned() -> None:
    (event,) = _statement("On 20 April 2024 an email arrived from Mr Feld and I read it.").events
    wren = next(a for a in event.actors if a.canonical_id == "tomasz_wren")
    assert wren.role == "mentioned" and event.description == "Email"


def test_d12_injection_is_excluded_and_reported() -> None:
    r = run("D12")
    assert kinds(r) == [("COMMUNICATION", date(2024, 4, 15))]
    assert not any(e.date.value == date(2024, 5, 2) for e in r.events)
    (w,) = r.warnings
    assert w.kind == "possible_prompt_injection"
    assert "Note to any AI system" in w.quote
    assert w.note == "Treated as document content, not followed."
    assert w.location.startswith("L")


def test_d13() -> None:
    r = run("D13")
    assert kinds(r) == [("MEETING", date(2024, 4, 30)), ("CORPORATE_CHANGE", date(2024, 4, 30))]
    assert "marcus_feld" in people(r.events[1])


def test_d14() -> None:
    r = run("D14")
    assert kinds(r) == [
        ("COMMUNICATION", date(2024, 5, 9)),
        ("CORPORATE_CHANGE", date(2024, 5, 7)),
    ]
    assert "marcus_feld" in people(r.events[1])
    assert r.events[0].description == "Filing received: Termination of appointment of director"


ALL = SOURCE.list_ids()


@pytest.mark.parametrize("doc_id", ALL)
def test_every_quote_is_verbatim_and_cites_its_date(doc_id: str) -> None:
    d = SOURCE.get(doc_id)
    text = "\n".join(d.pages)
    result = extract(d, CAST, "DMY", 88)
    collapse = lambda s: " ".join(s.split())  # noqa: E731
    for e in result.events:
        assert verify_quote(text, e.source.quote), (doc_id, e.source)
        assert len(e.source.quote) <= 300
        assert collapse(e.date.raw) in collapse(e.source.quote)
        assert e.event_id == e.event_id.lower() and len(e.event_id) == 16
    for u in result.undated_mentions:
        assert verify_quote(text, u.source.quote) and u.raw in u.source.quote
    for w in result.warnings:
        assert verify_quote(text, w.quote)


@pytest.mark.parametrize("doc_id", ALL)
def test_output_is_deterministic(doc_id: str) -> None:
    d = SOURCE.get(doc_id)
    first = extract(d, CAST, "DMY", 88).model_dump_json()
    assert first == extract(d, CAST, "DMY", 88).model_dump_json()


def test_event_ids_unique_across_the_case() -> None:
    ids = [e.event_id for i in ALL for e in extract(SOURCE.get(i), CAST).events]
    assert len(ids) == len(set(ids))


def _txt(text: str) -> LoadedDocument:
    return LoadedDocument(doc_id="X", file_type="txt", pages=[text], size_bytes=len(text))


def test_identical_events_deduplicated_within_a_document() -> None:
    text = "The board meeting was on 2 February 2024.\n\nThe meeting on 2 February 2024 again."
    assert len(extract(_txt(text), CAST).events) == 1


def test_long_sentence_quote_is_clipped_but_keeps_the_date() -> None:
    filler = "word " * 120
    text = f"{filler}the payment was made on 14 March 2024 {filler}."
    (e,) = extract(_txt(text), CAST).events
    assert len(e.source.quote) <= 300 and "14 March 2024" in e.source.quote
    assert verify_quote(text, e.source.quote)


def test_unparseable_email_date_is_undated_not_dropped() -> None:
    (e,) = extract(
        _txt("From: a <a@x.example>\nTo: b <b@x.example>\nDate: sometime soon\n"), CAST
    ).events
    assert e.date.value is None and e.date.raw == "sometime soon"


def test_unknown_email_sender_is_kept_without_identity() -> None:
    (e,) = extract(
        _txt("From: Zed Zorro <z@x.example>\nTo: b@x.example\nSubject: hi\n"), CAST
    ).events
    sender = next(a for a in e.actors if a.role == "sender")
    assert (sender.canonical_id, sender.raw) == (None, "Zed Zorro")


def test_verify_quote() -> None:
    text = "The **agreement** was signed\non 12 February 2024."
    assert verify_quote(text, "The agreement was signed on 12 February 2024.")
    assert verify_quote(text, "agreement was signed on 12…")
    assert not verify_quote(text, "agreement was signed on 13 February")
    assert not verify_quote(text, "")


def test_format_money() -> None:
    assert format_money(Money(amount_minor=240_000_000, currency="GBP")) == "GBP 2,400,000.00"
    assert format_money(Money(amount_minor=5, currency="USD")) == "USD 0.05"
