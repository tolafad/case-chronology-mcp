"""Render a Chronology as markdown for lawyer review (pure; no clock, no I/O)."""

import re

from case_chronology.domain.chronology.formatting import fmt_event_date
from case_chronology.domain.models import (
    Chronology,
    ChronologyEntry,
    Event,
    EventDate,
    PersonEntry,
    PersonTimeline,
)

CONFLICT_LABEL = "CONFLICT – needs lawyer review"
_STATUS_LABELS = {
    "OK": "OK",
    "MERGED": "MERGED",
    "CONFLICT": CONFLICT_LABEL,
    "POSSIBLE_DUPLICATE": "POSSIBLE DUPLICATE",
    "UNDATED": "UNDATED",
}


def _cell(text: str) -> str:
    """Make document-derived text safe in markdown: no table breaks, no raw HTML."""
    flat = " ".join(text.split())
    escaped = flat.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return escaped.replace("|", "\\|")


def _date_label(d: EventDate) -> str:
    label = fmt_event_date(d)
    if d.approximate:
        label = f"≈ {label}"
    if d.ambiguous:
        label += " ⚠"
    return label


def _short_ids(doc_ids: set[str]) -> dict[str, str]:
    """'D05_bank_note' -> 'D05' when that prefix is unique, else the full id."""
    prefixes = [d.split("_")[0] for d in doc_ids]
    return {d: (d.split("_")[0] if prefixes.count(d.split("_")[0]) == 1 else d) for d in doc_ids}


def _unique(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))


def _people(entry: ChronologyEntry, names: dict[str, str]) -> str:
    found = [
        names.get(a.canonical_id, a.raw) if a.canonical_id else a.raw
        for v in entry.versions
        for a in v.actors
    ]
    return ", ".join(_unique(found))


def _event_text(entry: ChronologyEntry) -> str:
    return "; ".join(_unique([v.description for v in entry.versions]))


def render_markdown(
    chron: Chronology,
    names: dict[str, str],
    document_count: int,
    generated_at: str,
) -> str:
    """Render the chronology. `generated_at` is passed in so output is reproducible."""
    doc_ids = (
        {v.source.doc_id for e in chron.entries for v in e.versions}
        | {f.doc_id for f in chron.flagged}
        | {m.source.doc_id for m in chron.undated_mentions}
    )
    short = _short_ids(doc_ids)

    def cite(event: Event) -> str:
        return f"[{short[event.source.doc_id]} {event.source.location}]"

    def shorten(text: str) -> str:
        for full in sorted(doc_ids, key=len, reverse=True):
            text = text.replace(full, short[full])
        return text

    event_cell = _event_text

    dated = [e for e in chron.entries if e.status != "UNDATED"]
    undated = [e for e in chron.entries if e.status == "UNDATED"]
    out = [
        "# Chronology (draft for lawyer review)",
        "",
        f"{document_count} documents · generated {generated_at}",
        "",
        "Every entry cites its source. Where sources disagree, every version is shown and nothing "
        "is chosen for you. ≈ = approximate date · ⚠ = date format ambiguous.",
        "",
        "| Date | Event | People | Sources | Status |",
        "|---|---|---|---|---|",
    ]
    for e in dated:
        dates = " vs ".join(_unique([_date_label(v.date) for v in e.versions]))
        sources = " ".join(cite(v) for v in e.versions)
        out.append(
            f"| {_cell(dates)} | {_cell(event_cell(e))} `#{e.entry_id}` | "
            f"{_cell(_people(e, names))} | {_cell(sources)} | {_STATUS_LABELS[e.status]} |"
        )
    if not dated:
        out.append("| — | No dated events | | | |")

    with_notes = [e for e in chron.entries if e.notes]
    out += ["", "## Notes on entries", ""]
    out += [f"- `#{e.entry_id}`: " + " ".join(shorten(n) for n in e.notes) for e in with_notes]
    if not with_notes:
        out.append("None.")

    conflicts = [e for e in chron.entries if e.status == "CONFLICT"]
    out += ["", "## Conflicts needing review", ""]
    for e in conflicts:
        title = " vs ".join(_unique([_date_label(v.date) for v in e.versions]))
        out += [
            f"### {title} — {event_cell(e)} `#{e.entry_id}`",
            "",
            f"**{CONFLICT_LABEL}** (sources disagree on: {', '.join(e.conflict_fields)})",
            "",
        ]
        for v in e.versions:
            out.append(
                f"- **{_date_label(v.date)}** — {cite(v)} “{_cell(v.source.quote)}” "
                f"(date as written: “{_cell(v.date.raw)}”)"
            )
        out.append("")
    if not conflicts:
        out += ["None.", ""]

    possible = [e for e in chron.entries if e.related_entry_ids]
    out += ["## Possible duplicates", ""]
    for e in possible:
        refs = ", ".join(f"`#{r}`" for r in e.related_entry_ids)
        out.append(
            f"- `#{e.entry_id}` {_cell(event_cell(e))} {' '.join(cite(v) for v in e.versions)}"
            f" may be the same event as {refs}. Kept separate for you to decide."
        )
    if not possible:
        out.append("None.")

    out += ["", "## Could not be dated", ""]
    for e in undated:
        v = e.versions[0]
        out.append(f"- {cite(v)} {_cell(v.description)} — “{_cell(v.source.quote)}”")
    for m in chron.undated_mentions:
        out.append(
            f"- [{short[m.source.doc_id]} {m.source.location}] “{_cell(m.source.quote)}” "
            f"(relative date “{_cell(m.raw)}”, not resolved)"
        )
    if not undated and not chron.undated_mentions:
        out.append("None.")

    out += ["", "## Flagged content", ""]
    for f in chron.flagged:
        out.append(
            f"- [{short[f.doc_id]} {f.location}] “{_cell(f.quote)}” — possible prompt injection. "
            f"{f.note}"
        )
    if not chron.flagged:
        out.append("None.")

    out += ["", "## Source key", ""]
    out += [f"- {short[d]}: `{d}`" for d in sorted(doc_ids)]
    if not doc_ids:
        out.append("None.")
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)) + "\n"


def _role_cell(row: PersonEntry) -> str:
    others = [r for r in row.roles if r != row.role]
    return row.role + (f" (also {', '.join(others)})" if others else "")


def render_person_markdown(timeline: PersonTimeline) -> str:
    """Markdown for one person's timeline. Pure: no clock, so the output is reproducible."""
    entries = [row.entry for row in timeline.entries]
    short = _short_ids({v.source.doc_id for e in entries for v in e.versions})

    def cite(event: Event) -> str:
        return f"[{short[event.source.doc_id]} {event.source.location}]"

    counts = timeline.counts
    out = [
        f"# {_cell(timeline.person.name)} — who knew what, when (draft for lawyer review)",
        "",
        f"{counts['entries']} entries · knew: {counts['knew']} · acted: {counts['acted']}",
        "",
        "Roles: sender and recipient come from email/memo headers; actor and mentioned are a "
        "heuristic from where the name sits in the text. *knew* = sender or recipient of a "
        "communication, or present at a meeting; it is not proof the person read or understood "
        "it. Where sources disagree, every version is shown and nothing is chosen for you. "
        "≈ = approximate date · ⚠ = date format ambiguous.",
        "",
        "| Date | Event | Role | Sources | Status |",
        "|---|---|---|---|---|",
    ]
    for row in timeline.entries:
        e = row.entry
        dates = " vs ".join(_unique([_date_label(v.date) for v in e.versions]))
        sources = " ".join(cite(v) for v in e.versions)
        out.append(
            f"| {_cell(dates)} | {_cell(_event_text(e))} `#{e.entry_id}` | "
            f"{_cell(_role_cell(row))} | {_cell(sources)} | {_STATUS_LABELS[e.status]} |"
        )
    if not timeline.entries:
        out.append("| — | No entries for this person | | | |")

    conflicts = [e for e in entries if e.status == "CONFLICT"]
    out += ["", "## Conflicts needing review", ""]
    for e in conflicts:
        out += [f"### {_cell(_event_text(e))} `#{e.entry_id}`", "", f"**{CONFLICT_LABEL}**", ""]
        for v in e.versions:
            out.append(
                f"- **{_date_label(v.date)}** — {cite(v)} “{_cell(v.source.quote)}” "
                f"(date as written: “{_cell(v.date.raw)}”)"
            )
        out.append("")
    if not conflicts:
        out += ["None.", ""]

    ids = sorted({v.source.doc_id for e in entries for v in e.versions})
    out += ["## Source key", ""]
    out += [f"- {short[d]}: `{d}`" for d in ids] or ["None."]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)) + "\n"
