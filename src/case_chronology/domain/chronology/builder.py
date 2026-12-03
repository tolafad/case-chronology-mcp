"""Group matched events into chronology entries and classify them (ADR-002, ADR-007). Pure.

Principles: never silently pick a version (disagreement is CONFLICT with every version kept),
never silently merge (weak matches stay separate and cross-referenced), and undated events are
listed as undated. Output depends only on the input events, never on their order.
"""

import hashlib
import re
from collections.abc import Iterable, Sequence
from datetime import date

from case_chronology.domain.chronology.formatting import (
    alternate_reading,
    fmt_date,
    fmt_event_date,
)
from case_chronology.domain.chronology.matcher import (
    MAX_CLUSTER,
    PairDecision,
    UnionFind,
    decide_pairs,
)
from case_chronology.domain.extraction.events import classify_sentence, extract
from case_chronology.domain.models import (
    Cast,
    Chronology,
    ChronologyEntry,
    EntryStatus,
    Event,
    EventDate,
    FlaggedItem,
    LoadedDocument,
    UndatedMention,
)

_PRECISION_RANK = {"day": 0, "month": 1, "year": 2, "unknown": 3}


def _contains(coarse: EventDate, fine: EventDate) -> bool:
    """True when `fine` falls inside `coarse` (14 Mar 2024 inside Mar 2024 or 2024)."""
    if coarse.value is None or fine.value is None:
        return False
    if _PRECISION_RANK[coarse.precision] <= _PRECISION_RANK[fine.precision]:
        return False
    if coarse.precision == "year":
        return coarse.value.year == fine.value.year
    return (coarse.value.year, coarse.value.month) == (fine.value.year, fine.value.month)


def _compatible(a: EventDate, b: EventDate) -> bool:
    same = (a.value, a.precision) == (b.value, b.precision)
    return same or _contains(a, b) or _contains(b, a)


def location_key(location: str) -> tuple[int, ...]:
    """Natural sort for locations: 'p1 L9' before 'p1 L20' (a string sort would not)."""
    return tuple(int(n) for n in re.findall(r"\d+", location))


def _version_key(event: Event) -> tuple[date, str, str, str]:
    return (
        event.date.value or date.max,
        event.source.doc_id,
        event.source.location,
        event.event_id,
    )


def entry_id_for(events: Iterable[Event]) -> str:
    """Stable id from the sorted event ids: same input, same ids, in any order."""
    joined = "|".join(sorted(e.event_id for e in events))
    return hashlib.sha1(joined.encode(), usedforsecurity=False).hexdigest()[:12]  # an id only


def _classify_cluster(
    versions: Sequence[Event],
) -> tuple[EntryStatus, list[str], date | None, list[str]]:
    """(status, conflict_fields, sort_date, notes) for one cluster of matched events."""
    dates = [v.date for v in versions]
    dated = [d for d in dates if d.value is not None]
    notes: list[str] = []
    if len(versions) == 1:
        return ("OK" if dated else "UNDATED"), [], (dated[0].value if dated else None), notes
    if all(_compatible(a, b) for i, a in enumerate(dates) for b in dates[i + 1 :]):
        most_precise = min(dated, key=lambda d: _PRECISION_RANK[d.precision])
        if len({(d.value, d.precision) for d in dates}) > 1:
            shown = " / ".join(sorted({fmt_event_date(d) for d in dates}))
            notes.append(f"Dates of different precision are compatible: {shown}.")
        return "MERGED", [], most_precise.value, notes
    earliest = min(d.value for d in dated if d.value is not None)
    return "CONFLICT", ["date"], earliest, notes


def _version_notes(versions: Sequence[Event]) -> list[str]:
    notes: list[str] = []
    for v in versions:
        prefix = f"{v.source.doc_id}: " if len(versions) > 1 else ""
        if v.date.ambiguous and v.date.value is not None:
            other = alternate_reading(v.date)
            alt = f"; could be {fmt_date(other)}" if other else ""
            notes.append(f"{prefix}Date format ambiguous: read as {fmt_date(v.date.value)}{alt}")
        if v.date.approximate:
            notes.append(f"{prefix}Approximate date ({v.date.raw})")
    return notes


def build(
    events: Sequence[Event],
    flagged: Sequence[FlaggedItem],
    undated_mentions: Sequence[UndatedMention],
    window_days: int,
    org_ids: frozenset[str] = frozenset(),
) -> Chronology:
    """Build the chronology from extracted events."""
    by_id = {e.event_id: e for e in events}
    decisions = decide_pairs(events, window_days, org_ids)
    union = UnionFind(by_id)
    for d in decisions:
        if d.verdict == "match":
            union.union(d.a, d.b)
    clusters = union.groups()
    entry_of = {
        eid: entry_id_for(by_id[m] for m in members) for members in clusters for eid in members
    }
    reasons: dict[str, list[PairDecision]] = {}
    for d in decisions:
        if d.verdict == "match":
            reasons.setdefault(entry_of[d.a], []).append(d)

    related: dict[str, set[str]] = {}
    related_notes: dict[str, list[str]] = {}
    for d in decisions:
        if d.verdict == "possible" and entry_of[d.a] != entry_of[d.b]:
            for mine, other, other_event in (
                (entry_of[d.a], entry_of[d.b], by_id[d.b]),
                (entry_of[d.b], entry_of[d.a], by_id[d.a]),
            ):
                related.setdefault(mine, set()).add(other)
                related_notes.setdefault(mine, []).append(
                    f"Possible duplicate of an entry from {other_event.source.doc_id}: {d.reason}."
                )

    entries: list[ChronologyEntry] = []
    for members in clusters:
        versions = sorted((by_id[m] for m in members), key=_version_key)
        eid = entry_of[members[0]]
        status, fields, sort_date, notes = _classify_cluster(versions)
        for d in sorted(reasons.get(eid, []), key=lambda p: (p.a, p.b)):
            docs = sorted((by_id[d.a].source.doc_id, by_id[d.b].source.doc_id))
            notes.append(f"{docs[0]} and {docs[1]} matched: {d.reason}.")
        if status == "CONFLICT":
            notes.append("Sources disagree on: date.")
        notes += _version_notes(versions)
        if len(versions) > MAX_CLUSTER:
            notes.append("Large cluster — check grouping")
        links = sorted(related.get(eid, set()))
        notes += sorted(set(related_notes.get(eid, [])))
        if status == "OK" and links:
            status = "POSSIBLE_DUPLICATE"
        entries.append(
            ChronologyEntry(
                entry_id=eid,
                status=status,
                sort_date=sort_date,
                versions=versions,
                conflict_fields=fields,
                related_entry_ids=links,
                notes=notes,
            )
        )
    entries.sort(key=lambda e: (e.sort_date is None, e.sort_date or date.max, e.entry_id))

    kept = sorted(
        (m for m in undated_mentions if classify_sentence(m.source.quote)[0] != "OTHER"),
        key=lambda m: (m.source.doc_id, location_key(m.source.location), m.raw),
    )
    items = sorted(flagged, key=lambda f: (f.doc_id, location_key(f.location)))

    def count(status: EntryStatus) -> int:
        return sum(1 for e in entries if e.status == status)

    stats = {
        "entries": len(entries),
        "merged": count("MERGED"),
        "conflicts": count("CONFLICT"),
        "possible_duplicates": count("POSSIBLE_DUPLICATE"),
        "undated": count("UNDATED"),
        "flagged": len(items),
    }
    return Chronology(entries=entries, flagged=items, undated_mentions=kept, stats=stats)


def build_case_chronology(
    docs: Iterable[LoadedDocument],
    cast: Cast,
    date_order: str,
    threshold: int,
    window_days: int,
) -> Chronology:
    """Extract every document and build the chronology (pure; callers supply the documents)."""
    events: list[Event] = []
    flagged: list[FlaggedItem] = []
    mentions: list[UndatedMention] = []
    for doc in sorted(docs, key=lambda d: d.doc_id):
        result = extract(doc, cast, date_order, threshold)
        events += result.events
        mentions += result.undated_mentions
        flagged += [
            FlaggedItem(doc_id=doc.doc_id, location=w.location, quote=w.quote, note=w.note)
            for w in result.warnings
        ]
    org_ids = frozenset(m.canonical_id for m in cast.members if m.kind == "organisation")
    return build(events, flagged, mentions, window_days, org_ids)
