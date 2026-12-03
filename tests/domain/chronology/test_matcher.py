from datetime import date

import pytest
from helpers import ev

from case_chronology.domain.chronology.builder import location_key
from case_chronology.domain.chronology.matcher import (
    PairDecision,
    UnionFind,
    decide,
    decide_pairs,
    overlap,
)
from case_chronology.domain.extraction.events import extract
from case_chronology.domain.models import Cast, Event, LoadedDocument

NO_ORGS: frozenset[str] = frozenset()


def verdict(a: Event, b: Event, window: int = 30, orgs: frozenset[str] = NO_ORGS) -> str:
    return decide(a, b, window, orgs).verdict


# ---- synthetic rule tests -------------------------------------------------------------------


def test_transfer_equal_amount_matches_even_with_different_dates_and_no_shared_people() -> None:
    a = ev("A", when=date(2024, 3, 14), people=(("x", "actor"),))
    b = ev("B", when=date(2024, 3, 21), people=(("y", "actor"),))
    assert verdict(a, b) == "match"


def test_transfer_different_amounts_never() -> None:
    assert verdict(ev("A", amount=100), ev("B", amount=200)) == "never"


def test_transfer_missing_amount_possible_only_with_overlap() -> None:
    assert verdict(ev("A", amount=None), ev("B", amount=100)) == "possible"
    far = ev("B", amount=100, people=(("zzz", "actor"),))
    assert verdict(ev("A", amount=None), far) == "never"


def test_same_document_is_not_a_candidate() -> None:
    assert decide_pairs([ev("A", location="L1"), ev("A", location="L2")], 30) == []


def test_window_boundary() -> None:
    a, b = ev("A", when=date(2024, 3, 1)), ev("B", when=date(2024, 3, 31))
    assert verdict(a, b, 30) == "match"  # exactly 30 days apart is inside the window
    assert verdict(a, b, 29) == "never"
    assert verdict(a, ev("B", when=date(2024, 4, 1)), 30) == "never"


def test_undated_never_merges_but_may_cross_reference() -> None:
    dated, undated = ev("A"), ev("B", when=None)
    assert verdict(dated, undated) == "possible"  # would match ignoring the window
    assert verdict(dated, ev("B", when=None, amount=999)) == "never"


def test_communication_rules() -> None:
    def mail(doc: str, sender: str, text: str) -> Event:
        return ev(
            doc,
            "COMMUNICATION",
            amount=None,
            people=((sender, "sender"),),
            description=text,
        )

    same = "Email from Priya Raman to Marcus Feld: Kestrel agreement follow-up"
    assert verdict(mail("A", "p", same), mail("B", "p", same)) == "match"
    assert verdict(mail("A", "p", same), mail("B", "q", same)) == "never"
    unknown = ev("B", "COMMUNICATION", amount=None, people=(), description=same)
    assert verdict(mail("A", "p", same), unknown) == "never"
    assert verdict(mail("A", "p", same), mail("B", "p", "Totally different words here")) == "never"
    close = "Email from Priya Raman to Marcus Feld: Kestrel contract follow up call"
    assert verdict(mail("A", "p", same), mail("B", "p", close)) in {"match", "possible"}


def test_other_types_need_people_overlap_then_same_day_or_text() -> None:
    people = (("p", "actor"), ("q", "actor"))
    a = ev("A", "MEETING", amount=None, people=people, quote="board met about kestrel")
    same_day = ev("B", "MEETING", amount=None, people=people, quote="unrelated words entirely")
    assert verdict(a, same_day) == "match"
    other_day = ev(
        "B", "MEETING", date(2024, 3, 20), amount=None, people=people, quote="unrelated words"
    )
    assert verdict(a, other_day) == "never"
    similar = ev(
        "B", "MEETING", date(2024, 3, 20), amount=None, people=people,
        quote="board met about kestrel",
    )  # fmt: skip
    assert verdict(a, similar) == "match"
    strangers = ev("B", "MEETING", amount=None, people=(("zz", "actor"),), quote=a.source.quote)
    assert verdict(a, strangers) == "never"


def test_text_similarity_possible_band() -> None:
    people = (("p", "actor"),)
    a = ev("A", "MEETING", amount=None, people=people, quote="the board approved the plan today")
    # token_set_ratio("...", "plan overview") is about 48: between TEXT_POSSIBLE and TEXT_MATCH.
    b = ev("B", "MEETING", date(2024, 3, 20), amount=None, people=people, quote="plan overview")
    assert decide(a, b, 30, NO_ORGS).verdict == "possible"
    c = ev(
        "C", "MEETING", date(2024, 3, 20), amount=None, people=people, quote="finance team reviewed"
    )
    assert decide(a, c, 30, NO_ORGS).verdict == "never"


def test_month_precision_is_not_a_same_day_match() -> None:
    people = (("p", "actor"),)
    a = ev("A", "MEETING", amount=None, people=people, quote="aaa bbb")
    b = ev("B", "MEETING", precision="month", amount=None, people=people, quote="xxx yyy")
    assert verdict(a, b) == "never"


def test_overlap_uses_organisations_only_when_nobody_names_a_person() -> None:
    orgs = frozenset({"corp"})
    both_orgs_a = ev("A", people=(("corp", "actor"),))
    both_orgs_b = ev("B", people=(("corp", "actor"),))
    assert overlap(both_orgs_a, both_orgs_b, orgs) == 1.0
    with_person = ev("C", people=(("corp", "actor"), ("alice", "actor")))
    assert overlap(with_person, both_orgs_a, orgs) == 0.0  # one side names a person, the other not
    assert (
        overlap(with_person, ev("D", people=(("corp", "actor"), ("alice", "actor"))), orgs) == 1.0
    )
    assert overlap(ev("E", people=()), both_orgs_a, orgs) == 0.0


def test_overlap_coefficient_not_jaccard() -> None:
    thin = ev("A", people=(("p", "actor"),))
    rich = ev("B", people=(("p", "actor"), ("q", "actor"), ("r", "actor"), ("s", "actor")))
    assert overlap(thin, rich, NO_ORGS) == 1.0


def test_decision_is_symmetric_and_ids_sorted() -> None:
    a, b = ev("A", when=date(2024, 3, 14)), ev("B", when=date(2024, 3, 21))
    assert decide(a, b, 30, NO_ORGS) == decide(b, a, 30, NO_ORGS)
    d = decide(b, a, 30, NO_ORGS)
    assert d.a <= d.b


def test_union_find_is_order_independent() -> None:
    items = ["e1", "e2", "e3", "e4", "e5"]
    pairs = [("e1", "e2"), ("e3", "e2"), ("e5", "e4")]
    first = UnionFind(items)
    for a, b in pairs:
        first.union(a, b)
    second = UnionFind(reversed(items))
    for a, b in reversed(pairs):
        second.union(b, a)
    assert first.groups() == second.groups() == [["e1", "e2", "e3"], ["e4", "e5"]]


def test_location_key_sorts_naturally() -> None:
    assert sorted(["L20", "L9", "p1 L3"], key=location_key) == ["p1 L3", "L9", "L20"]


# ---- the real sample case ---------------------------------------------------------------------


@pytest.fixture(scope="module")
def sample_events(sample_docs: list[LoadedDocument], sample_cast: Cast) -> dict[str, list[Event]]:
    return {d.doc_id[:3]: extract(d, sample_cast).events for d in sample_docs}


def pick(events: dict[str, list[Event]], doc: str, etype: str) -> Event:
    (hit,) = [e for e in events[doc] if e.event_type == etype]
    return hit


def orgs_of(cast: Cast) -> frozenset[str]:
    return frozenset(m.canonical_id for m in cast.members if m.kind == "organisation")


def test_sample_positive_pairs(sample_events: dict[str, list[Event]], sample_cast: Cast) -> None:
    orgs = orgs_of(sample_cast)
    t1 = decide(
        pick(sample_events, "D01", "MEETING"), pick(sample_events, "D02", "MEETING"), 30, orgs
    )
    t2 = decide(
        pick(sample_events, "D05", "TRANSFER"), pick(sample_events, "D06", "TRANSFER"), 30, orgs
    )
    d13 = [e for e in sample_events["D13"] if e.event_type == "CORPORATE_CHANGE"][0]
    t8 = decide(d13, pick(sample_events, "D14", "CORPORATE_CHANGE"), 30, orgs)
    assert [t1.verdict, t2.verdict, t8.verdict] == ["match", "match", "match"]


def all_decisions(
    events: dict[str, list[Event]], window: int, cast: Cast
) -> dict[tuple[str, str], PairDecision]:
    flat = [e for evs in events.values() for e in evs]
    doc_of = {e.event_id: e.source.doc_id[:3] for e in flat}
    return {
        tuple(sorted((doc_of[d.a], doc_of[d.b]))): d  # type: ignore[misc]
        for d in decide_pairs(flat, window, orgs_of(cast))
    }


def test_sample_negative_pairs(sample_events: dict[str, list[Event]], sample_cast: Cast) -> None:
    decisions = all_decisions(sample_events, 30, sample_cast)
    assert decisions[("D04", "D08")].verdict == "never"  # different senders
    assert decisions[("D05", "D09")].verdict == "never"  # different amounts
    assert decisions[("D09", "D10")].verdict == "never"  # 31 days apart
    assert ("D04", "D05") not in decisions  # instruction (communication) vs execution (transfer)
    d14_received = [e for e in sample_events["D14"] if e.event_type == "COMMUNICATION"]
    assert d14_received and ("D13", "D14") in decisions
    assert decisions[("D13", "D14")].verdict == "match"  # only the two resignation events pair up


def test_window_sensitivity_of_the_retainer_false_alarm(
    sample_events: dict[str, list[Event]], sample_cast: Cast
) -> None:
    assert all_decisions(sample_events, 45, sample_cast)[("D09", "D10")].verdict == "match"
