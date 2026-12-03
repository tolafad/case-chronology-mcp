"""Document summaries: title, type and header date, derived from the text alone."""

import re
from datetime import date

from case_chronology.domain.models import DocumentSummary, LoadedDocument

_MONTHS = {
    m: i
    for i, names in enumerate(
        [
            ("january", "jan"),
            ("february", "feb"),
            ("march", "mar"),
            ("april", "apr"),
            ("may",),
            ("june", "jun"),
            ("july", "jul"),
            ("august", "aug"),
            ("september", "sep", "sept"),
            ("october", "oct"),
            ("november", "nov"),
            ("december", "dec"),
        ],
        start=1,
    )
    for m in names
}
_HEADER_RE = re.compile(
    r"^\s*(?:Date|Date of meeting|Payment date|Execution date)\s*:\s*(.+?)\s*$",
    re.IGNORECASE | re.MULTILINE,
)
_WORD_DATE_RE = re.compile(r"^(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})$")
_NUMERIC_DATE_RE = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")
_EMPHASIS_RE = re.compile(r"(\*\*|__)")
_TITLE_MAX = 120

DOC_TYPES = (
    "email",
    "witness_statement",
    "minutes",
    "bank_note",
    "registry_note",
    "memo",
    "document",
)


def _strip_emphasis(text: str) -> str:
    return _EMPHASIS_RE.sub("", text)


def _parse_header_date(value: str, date_order: str) -> date | None:
    """Strict parser for the few header formats in use. Ticket 05 replaces it with dates.py."""
    try:
        if m := _WORD_DATE_RE.match(value):
            month = _MONTHS.get(m.group(2).casefold())
            return date(int(m.group(3)), month, int(m.group(1))) if month else None
        if m := _NUMERIC_DATE_RE.match(value):
            first, second, year = int(m.group(1)), int(m.group(2)), int(m.group(3))
            day, month = (first, second) if date_order == "DMY" else (second, first)
            return date(year, month, day)
    except ValueError:  # e.g. 31/02/2024: not a real date, so report no date
        return None
    return None


def _title(lines: list[str]) -> str:
    for line in lines:
        if line.startswith("# "):
            return line[2:].strip()[:_TITLE_MAX]
    for line in lines:
        if line.lower().startswith("subject:"):
            return line.split(":", 1)[1].strip()[:_TITLE_MAX]
    for line in lines:
        if line.strip():
            return line.strip()[:_TITLE_MAX]
    return ""


def _doc_type(text: str, lines: list[str]) -> str:
    """First match wins: email, witness_statement, minutes, bank_note, registry_note, memo."""
    head = [ln.lower() for ln in lines[:15]]
    first = next((ln for ln in lines if ln.strip()), "")
    # A markdown heading means a memo-style document whose From:/To: lines are not email headers.
    if (
        not first.startswith("#")
        and any(ln.startswith("from:") for ln in head)
        and any(ln.startswith(("to:", "subject:")) for ln in head)
    ):
        return "email"
    lowered = text.lower()
    if "witness statement" in lowered[:300]:
        return "witness_statement"
    if "minutes of a meeting" in lowered[:400] or "minutes of the meeting" in lowered[:400]:
        return "minutes"
    if any(k in lowered[:300] for k in ("payment advice", "payment note", "standing order")):
        return "bank_note"
    if "registry" in lowered[:200]:
        return "registry_note"
    if lowered.lstrip().startswith(("# internal memo", "# memorandum")) or "memo" in lowered[:200]:
        return "memo"
    return "document"


def summarise(doc: LoadedDocument, date_order: str = "DMY") -> DocumentSummary:
    """Build the DocumentSummary shown by list_documents. No I/O.

    doc_type checks run in this order: email (unless the text opens with a markdown heading),
    witness_statement, minutes, bank_note, registry_note, memo, then "document".
    doc_date comes only from a header line.
    """
    text = _strip_emphasis("\n".join(doc.pages))
    lines = text.splitlines()
    doc_date: date | None = None
    for m in _HEADER_RE.finditer(text):
        doc_date = _parse_header_date(m.group(1), date_order)
        if doc_date:
            break
    return DocumentSummary(
        doc_id=doc.doc_id,
        title=_title(lines),
        doc_type=_doc_type(text, lines),
        doc_date=doc_date,
        date_source="header" if doc_date else "none",
        pages=len(doc.pages) if doc.file_type == "pdf" else None,
    )
