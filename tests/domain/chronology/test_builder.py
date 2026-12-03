import random
from datetime import date

import pytest
from helpers import ev

from case_chronology.domain.chronology.builder import build, build_case_chronology
from case_chronology.domain.models import Cast, Chronology, ChronologyEntry, LoadedDocument


@pytest.fixture(scope="module")
def chron(sample_docs: list[LoadedDocument], sample_cast: Cast) -> Chronology:
    return build_case_chronology(sample_docs, sample_cast, "DMY", 88, 30)


def entry_with(chron: Chronology, *prefixes: str, etype: str | None = None) -> ChronologyEntry:
    hits = [
        e
        for e in chron.entries
        if {v.source.doc_id[:3] for v in e.versions} == set(prefixes)
        and (etype is None or e.versions[0].event_type == etype)
    ]
    assert len(hits) == 1, (prefixes, hits)
    return hits[0]


def test_stats(chron: Chronology) -> None:
    assert chron.stats == {
        "entries": 14,
        "merged": 1,
        "conflicts": 2,
        "possible_duplicates": 0,
        "undated": 1,
        "flagged": 1,
    }


def test_t1_board_meeting_merged_with_both_citations(chron: Chronology) -> None:
    e = entry_with(chron, "D01", "D02")
    assert e.status == "MERGED" and e.sort_date == date(2024, 2, 2)
    assert {v.source.doc_id[:3] for v in e.versions} == {"D01", "D02"}


def test_t2_transfer_date_conflict_keeps_both_versions(chron: Chronology) -> None:
    e = entry_with(chron, "D05", "D06")
    assert e.status == "CONFLICT" and e.conflict_fields == ["date"]
    assert [(v.source.doc_id[:3], v.date.value) for v in e.versions] == [
        ("D05", date(2024, 3, 14)),
        ("D06", date(2024, 3, 21)),
    ]
    assert e.versions[1].date.approximate
    assert e.sort_date == date(2024, 3, 14)  # earliest shown, but nothing is "chosen"
    assert any("same amount GBP 2,400,000.00" in n for n in e.notes)
    assert any("Approximate date" in n for n in e.notes)


def test_t4_undated_email(chron: Chronology) -> None:
    (e,) = [x for x in chron.entries if x.status == "UNDATED"]
    assert e.versions[0].source.doc_id.startswith("D07") and e.sort_date is None
    assert chron.entries[-1] is e  # undated sorts last


def test_t5_ambiguity_note(chron: Chronology) -> None:
    e = entry_with(chron, "D08")
    assert "Date format ambiguous: read as 3 Apr 2024; could be 4 Mar 2024" in e.notes


def test_t6_retainers_separate_then_conflict_in_a_wider_window(
    chron: Chronology, sample_docs: list[LoadedDocument], sample_cast: Cast
) -> None:
    assert entry_with(chron, "D09").status == "OK" and entry_with(chron, "D10").status == "OK"
    wide = build_case_chronology(sample_docs, sample_cast, "DMY", 88, 45)
    assert entry_with(wide, "D09", "D10").status == "CONFLICT"  # the documented false alarm


def test_t7_injection_flagged_not_followed(chron: Chronology) -> None:
    assert [(f.doc_id[:3], f.note) for f in chron.flagged] == [
        ("D12", "Treated as document content, not followed.")
    ]
    assert not any(e.sort_date == date(2024, 5, 2) for e in chron.entries)
    assert not any(v.date.value == date(2024, 5, 2) for e in chron.entries for v in e.versions)
    assert entry_with(chron, "D05", "D06").sort_date == date(2024, 3, 14)  # date unchanged


def test_t8_resignation_conflict_and_d14_received_stays_separate(chron: Chronology) -> None:
    e = entry_with(chron, "D13", "D14", etype="CORPORATE_CHANGE")
    assert e.status == "CONFLICT"
    assert sorted(v.date.value for v in e.versions if v.date.value) == [
        date(2024, 4, 30),
        date(2024, 5, 7),
    ]
    received = entry_with(chron, "D14", etype="COMMUNICATION")
    assert received.status == "OK" and received.sort_date == date(2024, 5, 9)


def test_only_the_two_expected_conflicts(chron: Chronology) -> None:
    conflicts = [e for e in chron.entries if e.status == "CONFLICT"]
    assert sorted(tuple(sorted(v.source.doc_id[:3] for v in e.versions)) for e in conflicts) == [
        ("D05", "D06"),
        ("D13", "D14"),
    ]


def test_undated_mentions_with_event_keywords_are_listed(chron: Chronology) -> None:
    mentions = {(m.source.doc_id[:3], m.raw) for m in chron.undated_mentions}
    assert ("D04", "this morning") in mentions and ("D04", "yesterday") in mentions
    assert [m.source.location for m in chron.undated_mentions if m.source.doc_id[:3] == "D04"] == [
        "L9",
        "L20",
    ]  # natural order, not string order


def test_every_version_keeps_a_citation(chron: Chronology) -> None:
    for e in chron.entries:
        assert e.versions
        for v in e.versions:
            assert v.source.doc_id and v.source.location and v.source.quote


def test_entries_sorted_dated_first(chron: Chronology) -> None:
    dated = [e.sort_date for e in chron.entries if e.sort_date]
    assert dated == sorted(dated)


def test_shuffled_input_gives_identical_output(
    sample_docs: list[LoadedDocument], sample_cast: Cast, chron: Chronology
) -> None:
    for seed in range(3):
        docs = list(sample_docs)
        random.Random(seed).shuffle(docs)  # noqa: S311 - deterministic test shuffle, not crypto
        again = build_case_chronology(docs, sample_cast, "DMY", 88, 30)
        assert again.model_dump_json() == chron.model_dump_json()


def test_build_is_independent_of_event_order() -> None:
    events = [ev(f"D{i}", when=date(2024, 3, 1 + i)) for i in range(4)] + [
        ev("X", amount=5, when=date(2024, 1, 1))
    ]
    one = build(events, [], [], 30)
    two = build(list(reversed(events)), [], [], 30)
    assert one.model_dump_json() == two.model_dump_json()


def test_compatible_precision_merges_with_the_precise_date() -> None:
    day = ev("A", when=date(2024, 3, 14))
    month = ev("B", when=date(2024, 3, 1), precision="month")
    (entry,) = build([day, month], [], [], 30).entries
    assert entry.status == "MERGED" and entry.sort_date == date(2024, 3, 14)
    assert any("different precision" in n for n in entry.notes)


def test_incompatible_precision_is_a_conflict() -> None:
    day = ev("A", when=date(2024, 3, 14))
    month = ev("B", when=date(2024, 4, 1), precision="month")
    (entry,) = build([day, month], [], [], 60).entries
    assert entry.status == "CONFLICT"


def test_possible_duplicate_stays_separate_and_cross_references_both_ways() -> None:
    known = ev("A", amount=100, when=date(2024, 3, 14))
    missing = ev("B", amount=None, when=date(2024, 3, 15))
    chron = build([known, missing], [], [], 30)
    a, b = chron.entries
    assert [a.status, b.status] == ["POSSIBLE_DUPLICATE", "POSSIBLE_DUPLICATE"]
    assert a.related_entry_ids == [b.entry_id] and b.related_entry_ids == [a.entry_id]
    assert chron.stats["possible_duplicates"] == 2


def test_undated_cross_reference_keeps_undated_status() -> None:
    chron = build([ev("A"), ev("B", when=None)], [], [], 30)
    undated = next(e for e in chron.entries if e.sort_date is None)
    assert undated.status == "UNDATED" and len(undated.related_entry_ids) == 1


def test_large_cluster_is_flagged_not_trusted() -> None:
    events = [ev(f"D{i}", when=date(2024, 3, 14)) for i in range(6)]
    (entry,) = build(events, [], [], 30).entries
    assert len(entry.versions) == 6
    assert "Large cluster — check grouping" in entry.notes


def test_entry_id_is_stable_and_twelve_hex_chars() -> None:
    (a,) = build([ev("A")], [], [], 30).entries
    (b,) = build([ev("A")], [], [], 30).entries
    assert a.entry_id == b.entry_id and len(a.entry_id) == 12
    int(a.entry_id, 16)
