"""Same-event matching between events from different documents (ADR-002, ADR-007). Pure.

Rules are type-specific because one blended score hid real conflicts and invented false ones.
The date is never part of any similarity score: a conflict *is* one event with two dates.
Thresholds are named constants; change them only with sample-case evidence and an ADR note.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import timedelta
from typing import Literal

from rapidfuzz import fuzz

from case_chronology.domain.extraction.events import format_money
from case_chronology.domain.models import Event

COMMS_MATCH = 80
COMMS_POSSIBLE = 60
TEXT_MATCH = 60
TEXT_POSSIBLE = 40
OVERLAP_MIN = 0.5
MAX_CLUSTER = 4

Verdict = Literal["match", "possible", "never"]


@dataclass(frozen=True)
class PairDecision:
    a: str  # event_id
    b: str  # event_id
    verdict: Verdict
    reason: str


def overlap(a: Event, b: Event, org_ids: frozenset[str]) -> float:
    """Overlap coefficient |A∩B| / min(|A|,|B|). Organisations count only if neither side
    names a person, because "Brightwater" appears in nearly every document."""
    ids_a = {x.canonical_id for x in a.actors if x.canonical_id}
    ids_b = {x.canonical_id for x in b.actors if x.canonical_id}
    people_a, people_b = ids_a - org_ids, ids_b - org_ids
    if people_a or people_b:
        left, right = people_a, people_b
    else:
        left, right = ids_a, ids_b
    if not left or not right:
        return 0.0
    return len(left & right) / min(len(left), len(right))


def _senders(event: Event) -> frozenset[str]:
    return frozenset(a.canonical_id for a in event.actors if a.role == "sender" and a.canonical_id)


def _content_verdict(a: Event, b: Event, org_ids: frozenset[str]) -> tuple[Verdict, str]:
    """Verdict on the evidence alone, ignoring dates and the window."""
    if a.event_type == "TRANSFER":
        if a.amount is not None and b.amount is not None:
            if a.amount == b.amount:
                return "match", f"same amount {format_money(a.amount)}"
            return "never", "different amounts"
        share = overlap(a, b, org_ids)
        if share >= OVERLAP_MIN:
            return "possible", f"amount missing on one side; parties overlap {share:.2f}"
        return "never", "amount missing and parties do not overlap"
    if a.event_type == "COMMUNICATION":
        sa, sb = _senders(a), _senders(b)
        if not sa or not sb or not sa & sb:
            return "never", "different or unknown senders"
        score = fuzz.token_sort_ratio(a.description, b.description)
        if score >= COMMS_MATCH:
            return "match", f"same sender; subject similarity {score:.0f}"
        if score >= COMMS_POSSIBLE:
            return "possible", f"same sender; subject similarity {score:.0f}"
        return "never", f"same sender but subject similarity only {score:.0f}"
    share = overlap(a, b, org_ids)
    if share < OVERLAP_MIN:
        return "never", f"people overlap only {share:.2f}"
    same_day = (
        a.date.precision == b.date.precision == "day"
        and a.date.value is not None
        and a.date.value == b.date.value
    )
    if same_day:
        return "match", f"people overlap {share:.2f}; same day"
    score = fuzz.token_set_ratio(a.source.quote, b.source.quote)
    if score >= TEXT_MATCH:
        return "match", f"people overlap {share:.2f}; text similarity {score:.0f}"
    if score >= TEXT_POSSIBLE:
        return "possible", f"people overlap {share:.2f}; text similarity {score:.0f}"
    return "never", f"people overlap {share:.2f} but text similarity only {score:.0f}"


def decide(a: Event, b: Event, window_days: int, org_ids: frozenset[str]) -> PairDecision:
    """Decide whether two events from different documents are the same real-world event."""
    first, second = sorted((a, b), key=lambda e: e.event_id)
    verdict, reason = _content_verdict(first, second, org_ids)
    if first.date.value is None or second.date.value is None:
        # Undated events never merge. Strong evidence earns a cross-reference at most.
        if verdict == "match":
            return PairDecision(first.event_id, second.event_id, "possible", f"undated; {reason}")
        return PairDecision(first.event_id, second.event_id, "never", f"undated; {reason}")
    gap = abs(first.date.value - second.date.value)
    if verdict != "never" and gap > timedelta(days=window_days):
        return PairDecision(
            first.event_id, second.event_id, "never", f"dates more than {window_days} days apart"
        )
    return PairDecision(first.event_id, second.event_id, verdict, reason)


def decide_pairs(
    events: Iterable[Event], window_days: int, org_ids: frozenset[str] = frozenset()
) -> list[PairDecision]:
    """Decisions for every pair of events with the same type from different documents."""
    ordered = sorted(events, key=lambda e: e.event_id)
    out: list[PairDecision] = []
    for i, a in enumerate(ordered):
        for b in ordered[i + 1 :]:
            if a.event_type == b.event_type and a.source.doc_id != b.source.doc_id:
                out.append(decide(a, b, window_days, org_ids))
    return out


class UnionFind:
    """Disjoint sets: group events that were matched, directly or through a chain."""

    def __init__(self, items: Iterable[str]) -> None:
        self._parent = {i: i for i in items}

    def find(self, item: str) -> str:
        while self._parent[item] != item:
            self._parent[item] = self._parent[self._parent[item]]  # path compression
            item = self._parent[item]
        return item

    def union(self, a: str, b: str) -> None:
        root_a, root_b = self.find(a), self.find(b)
        if root_a != root_b:
            # Always attach the larger id under the smaller so results never depend on order.
            low, high = sorted((root_a, root_b))
            self._parent[high] = low

    def groups(self) -> list[list[str]]:
        buckets: dict[str, list[str]] = {}
        for item in self._parent:
            buckets.setdefault(self.find(item), []).append(item)
        return sorted(sorted(members) for members in buckets.values())
