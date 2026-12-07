"""Turn the server's build_chronology output into rows for the page (pure; ADR-013).

The CSV has one row per *version*, so grouping by entry_id rebuilds each entry with every version
and citation. The undated phrases and flagged content are not in the CSV; they are cut from the
Markdown so that nothing is silently left out.
"""

import csv
import html
import io
from typing import Any

from workbench import models

COLUMNS = (
    "entry_id", "status", "date", "date_raw", "precision", "approximate", "ambiguous",
    "event_type", "description", "people", "amount_minor", "currency", "doc_id", "location",
    "quote", "conflict_fields", "related_entry_ids", "notes",
)  # fmt: skip
# The server prefixes an apostrophe to cells starting with these, for spreadsheets.
_FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")


class OutputFormatError(Exception):
    """The tool output is not in the shape this parser knows: fail rather than show part of it."""


def _unguard(cell: str) -> str:
    return cell[1:] if cell.startswith("'") and cell[1:].startswith(_FORMULA_STARTS) else cell


def _split(cell: str) -> list[str]:
    return [part for part in cell.split(";") if part]


def _version(row: dict[str, str]) -> models.Version:
    return models.Version(
        date=row["date"] or None,
        date_raw=row["date_raw"],
        precision=row["precision"],
        approximate=row["approximate"] == "true",
        ambiguous=row["ambiguous"] == "true",
        event_type=row["event_type"],
        description=row["description"],
        people=_split(row["people"]),
        amount_minor=int(row["amount_minor"]) if row["amount_minor"] else None,
        currency=row["currency"] or None,
        source=models.Source(doc_id=row["doc_id"], location=row["location"], quote=row["quote"]),
    )


def parse_entries(text: str) -> list[models.Entry]:
    """Entries in the server's order; each keeps all of its versions."""
    reader = csv.reader(io.StringIO(text, newline=""))
    if tuple(next(reader, [])) != COLUMNS:
        raise OutputFormatError("unexpected CSV columns")
    entries: dict[str, models.Entry] = {}  # dicts keep insertion order (like LinkedHashMap)
    try:
        for cells in reader:
            row = dict(zip(COLUMNS, map(_unguard, cells), strict=True))
            entry = entries.get(row["entry_id"])
            if entry is None:
                entry = entries[row["entry_id"]] = models.Entry(
                    entry_id=row["entry_id"],
                    status=row["status"],
                    conflict_fields=_split(row["conflict_fields"]),
                    related_entry_ids=_split(row["related_entry_ids"]),
                    notes=row["notes"],
                    versions=[],
                )
            entry.versions.append(_version(row))
    except (ValueError, csv.Error) as exc:  # wrong cell count, bad number
        raise OutputFormatError("unreadable CSV row") from exc
    return list(entries.values())


def section(markdown: str, heading: str) -> str:
    """Body of one `## heading` section as plain text, with the Markdown escaping undone.

    The server puts document text on single "- " lines, so a document cannot fake a heading.
    """
    lines = markdown.split("\n")
    try:
        start = lines.index(f"## {heading}") + 1
    except ValueError:
        raise OutputFormatError("expected section is missing") from None
    body: list[str] = []
    for line in lines[start:]:
        if line.startswith("## "):
            break
        body.append(line)
    return html.unescape("\n".join(body).strip().replace("\\|", "|"))


def source_key(markdown: str) -> str:
    """The sections above cite short ids (D12); this maps them to document ids."""
    return section(markdown, "Source key").replace("`", "")


def build_rows(result: dict[str, Any]) -> models.ChronologyRows:
    chron = models.Chronology.model_validate(result)
    return models.ChronologyRows(
        stats=chron.stats,
        entries=parse_entries(chron.csv),
        undated_text=section(chron.markdown, "Could not be dated"),
        flagged_text=section(chron.markdown, "Flagged content"),
        source_key=source_key(chron.markdown),
    )
