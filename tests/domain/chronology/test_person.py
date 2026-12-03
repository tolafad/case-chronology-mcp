from datetime import date

import pytest
from helpers import ev

from case_chronology.domain.chronology.builder import build, build_case_chronology
from case_chronology.domain.chronology.person import person_timeline, resolve_person
from case_chronology.domain.chronology.render_md import render_person_markdown
from case_chronology.domain.errors import CaseError
from case_chronology.domain.models import (
    Cast,
    CastMember,
    Chronology,
    LoadedDocument,
    PersonTimeline,
)


@pytest.fixture(scope="module")
def chron(sample_docs: list[LoadedDocument], sample_cast: Cast) -> Chronology:
    return build_case_chronology(sample_docs, sample_cast, "DMY", 88, 30)


def member(cast: Cast, canonical_id: str) -> CastMember:
    return next(m for m in cast.members if m.canonical_id == canonical_id)


def timeline(chron: Chronology, cast: Cast, canonical_id: str) -> PersonTimeline:
    return person_timeline(chron, member(cast, canonical_id))


def row_for(tl: PersonTimeline, *prefixes: str, on: date | None = None):  # type: ignore[no-untyped-def]
    hits = [
        r
        for r in tl.entries
        if {v.source.doc_id[:3] for v in r.entry.versions} == set(prefixes)
        and (on is None or r.entry.sort_date == on)
    ]
    assert len(hits) == 1, (prefixes, hits)
    return hits[0]


@pytest.mark.parametrize("name", ["Marcus Feld", "marcus feld", "Feldt", "Mr Feld", "  MF  "])
def test_feld_resolves_from_every_spelling(name: str, sample_cast: Cast) -> None:
    assert resolve_person(name, sample_cast, 88).canonical_id == "marcus_feld"


@pytest.mark.parametrize("name", ["Kestrel", "Kestrel Trading Ltd (BVI)", "Brightwater"])
def test_organisations_are_not_people(name: str, sample_cast: Cast) -> None:
    with pytest.raises(CaseError) as exc:
        resolve_person(name, sample_cast, 88)
    assert exc.value.code == "INVALID_INPUT" and "organisation" in exc.value.message


@pytest.mark.parametrize("name", ["John Smith", "Mr", "   "])
def test_unknown_names_are_rejected_and_list_the_cast(name: str, sample_cast: Cast) -> None:
    with pytest.raises(CaseError) as exc:
        resolve_person(name, sample_cast, 88)
    assert exc.value.code == "INVALID_INPUT"
    assert "Marcus Feld" in exc.value.message and "Helen Carver" in exc.value.message


def test_two_people_with_one_surname_is_ambiguous() -> None:
    cast = Cast(
        members=[
            CastMember(canonical_id="a", name="Anna Reed", kind="person"),
            CastMember(canonical_id="b", name="Ben Reed", kind="person"),
        ]
    )
    with pytest.raises(CaseError) as exc:
        resolve_person("Mr Reed", cast, 88)
    assert "more than one" in exc.value.message
    assert resolve_person("Anna Reed", cast, 88).canonical_id == "a"


def test_feld_timeline_has_the_expected_entries(chron: Chronology, sample_cast: Cast) -> None:
    tl = timeline(chron, sample_cast, "marcus_feld")
    d04 = row_for(tl, "D04")
    assert (d04.role, d04.knew, d04.acted) == ("recipient", True, False)
    assert d04.entry.sort_date == date(2024, 3, 10)
    t2 = row_for(tl, "D05", "D06")  # D06 names him as "Mr Marcus Feldt"
    assert t2.entry.status == "CONFLICT" and t2.role == "mentioned" and not t2.knew
    assert row_for(tl, "D11").entry.sort_date == date(2024, 4, 20)
    t8 = row_for(tl, "D13", "D14")
    assert t8.entry.status == "CONFLICT" and t8.role == "actor" and t8.acted
    d07 = row_for(tl, "D07")
    assert d07.entry.status == "UNDATED" and d07.role == "recipient" and d07.knew
    assert tl.entries[-1] is d07  # undated sorts last
    assert tl.counts == {
        "entries": len(tl.entries),
        "knew": sum(r.knew for r in tl.entries),
        "acted": sum(r.acted for r in tl.entries),
    }


def test_carver_is_a_cc_recipient_of_d04(chron: Chronology, sample_cast: Cast) -> None:
    row = row_for(timeline(chron, sample_cast, "helen_carver"), "D04")
    assert row.role == "recipient" and row.knew  # T9


def test_raman_is_sender_of_d04(chron: Chronology, sample_cast: Cast) -> None:
    row = row_for(timeline(chron, sample_cast, "priya_raman"), "D04")
    assert (row.role, row.knew, row.acted) == ("sender", True, True)


def test_order_matches_build_chronology(chron: Chronology, sample_cast: Cast) -> None:
    for who in ("marcus_feld", "priya_raman", "daniel_osei"):
        tl = timeline(chron, sample_cast, who)
        ids = [r.entry.entry_id for r in tl.entries]
        assert ids == [e.entry_id for e in chron.entries if e.entry_id in set(ids)]


def test_person_with_no_entries_gets_an_empty_timeline(sample_cast: Cast) -> None:
    empty = build([], [], [], 30)
    tl = person_timeline(empty, member(sample_cast, "marcus_feld"))
    assert tl.entries == [] and tl.counts == {"entries": 0, "knew": 0, "acted": 0}
    assert "No entries for this person" in render_person_markdown(tl)


def test_role_precedence_is_sender_actor_recipient_mentioned(sample_cast: Cast) -> None:
    both = ev(
        "D90",
        "COMMUNICATION",
        amount=None,
        people=(("marcus_feld", "recipient"), ("marcus_feld", "sender")),
    )
    only_mentioned = ev("D91", "OTHER", amount=None, people=(("marcus_feld", "mentioned"),))
    tl = person_timeline(
        build([both, only_mentioned], [], [], 30), member(sample_cast, "marcus_feld")
    )
    roles = {r.entry.versions[0].source.doc_id: r for r in tl.entries}
    assert roles["D90"].role == "sender" and roles["D90"].roles == ["sender", "recipient"]
    assert roles["D91"].role == "mentioned" and not roles["D91"].knew


def test_meeting_attendee_knew_but_mentioned_did_not(sample_cast: Cast) -> None:
    meeting = ev(
        "D92",
        "MEETING",
        amount=None,
        people=(("marcus_feld", "actor"), ("priya_raman", "mentioned")),
    )
    chron = build([meeting], [], [], 30)
    assert person_timeline(chron, member(sample_cast, "marcus_feld")).entries[0].knew
    assert not person_timeline(chron, member(sample_cast, "priya_raman")).entries[0].knew


def test_markdown_for_feld(chron: Chronology, sample_cast: Cast) -> None:
    md = render_person_markdown(timeline(chron, sample_cast, "marcus_feld"))
    assert md.startswith("# Marcus Feld — who knew what, when (draft for lawyer review)")
    assert "| Date | Event | Role | Sources | Status |" in md
    assert "14 Mar 2024 vs ≈ 21 Mar 2024" in md and "30 Apr 2024 vs 7 May 2024" in md
    assert md.count("CONFLICT – needs lawyer review") == 4  # two table rows, two sections
    assert "[D05 p1 L4]" in md and "[D06 L45]" in md
    assert "| — |" in md  # the undated D07 row
    assert md == render_person_markdown(timeline(chron, sample_cast, "marcus_feld"))


def test_markdown_escapes_document_text(sample_cast: Cast) -> None:
    nasty = ev(
        "D93",
        "OTHER",
        amount=None,
        people=(("marcus_feld", "actor"),),
        description="<script>x</script> | a",
    )
    tl = person_timeline(build([nasty], [], [], 30), member(sample_cast, "marcus_feld"))
    md = render_person_markdown(tl)
    assert "<script>" not in md and "&lt;script&gt;" in md and "\\|" in md
