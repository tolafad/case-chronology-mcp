"""Render a Chronology as RFC 4180 CSV, one row per version (pure)."""

import csv

from case_chronology.domain.models import Chronology, ChronologyEntry, Event

COLUMNS = (
    "entry_id", "status", "date", "date_raw", "precision", "approximate", "ambiguous",
    "event_type", "description", "people", "amount_minor", "currency", "doc_id", "location",
    "quote", "conflict_fields", "related_entry_ids", "notes",
)  # fmt: skip
_FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")


def guard(cell: str) -> str:
    """Stop Excel treating text as a formula: prefix risky cells with an apostrophe."""
    return "'" + cell if cell.startswith(_FORMULA_STARTS) else cell


class _Collector:
    """csv.writer only needs an object with write(); this avoids importing io in domain/."""

    def __init__(self) -> None:
        self.parts: list[str] = []

    def write(self, text: str) -> int:
        self.parts.append(text)
        return len(text)


def _people(event: Event, names: dict[str, str]) -> str:
    seen = [names.get(a.canonical_id, a.raw) if a.canonical_id else a.raw for a in event.actors]
    return ";".join(dict.fromkeys(seen))


def _row(entry: ChronologyEntry, v: Event, names: dict[str, str]) -> list[str]:
    cells = [
        entry.entry_id,
        entry.status,
        v.date.value.isoformat() if v.date.value else "",
        v.date.raw,
        v.date.precision,
        str(v.date.approximate).lower(),
        str(v.date.ambiguous).lower(),
        v.event_type,
        v.description,
        _people(v, names),
        str(v.amount.amount_minor) if v.amount else "",
        v.amount.currency if v.amount else "",
        v.source.doc_id,
        v.source.location,
        v.source.quote,
        ";".join(entry.conflict_fields),
        ";".join(entry.related_entry_ids),
        ";".join(entry.notes),
    ]
    return [guard(c) for c in cells]


def render_csv(chron: Chronology, names: dict[str, str]) -> str:
    sink = _Collector()
    writer = csv.writer(sink, lineterminator="\r\n")
    writer.writerow(COLUMNS)
    for entry in chron.entries:
        for version in entry.versions:
            writer.writerow(_row(entry, version, names))
    return "".join(sink.parts)
