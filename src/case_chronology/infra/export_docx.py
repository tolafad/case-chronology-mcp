"""Word export of a chronology: the only place this server writes a file (ADR-005).

Safety: the file name is built from a slug (never from raw input), the final path is checked to
be inside the output directory, an existing file is never overwritten, and the file appears
atomically (written to a temp file, then renamed).
"""

import contextlib
import os
import re
import tempfile
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path

from docx import Document
from docx.document import Document as DocumentObject
from docx.enum.section import WD_ORIENT
from docx.enum.text import WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt
from docx.table import Table, _Cell, _Row
from docx.text.paragraph import Paragraph

from case_chronology.domain.chronology.formatting import date_label, fmt_date, short_ids, unique
from case_chronology.domain.chronology.render_md import CONFLICT_LABEL
from case_chronology.domain.errors import CaseError
from case_chronology.domain.models import Chronology, ChronologyEntry, Event

NOTICE = (
    "DRAFT prepared with automated assistance for lawyer review. Every entry cites its source. "
    "Conflicts are flagged, not resolved."
)
CONFLICT_FILL = "F4CCCC"  # light red
DUPLICATE_FILL = "FFE699"  # light amber
HEADER = ("Date", "Event", "People", "Source")
COLUMN_CM = (3.2, 8.8, 6.5, 7.6)  # sums to the usable width of a landscape A4 page
_SLUG_MAX = 60
# XML 1.0 forbids most control characters; python-docx raises if one reaches a text run.
_BAD_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f￾￿]")


def slugify(matter_name: str) -> str:
    """Lowercase [a-z0-9-] only, at most 60 characters, never empty."""
    slug = re.sub(r"[^a-z0-9]+", "-", matter_name.casefold()).strip("-")[:_SLUG_MAX].strip("-")
    return slug or "matter"


def _clean(text: str) -> str:
    return _BAD_XML.sub("", " ".join(text.split()))


def _shade(cell: _Cell, fill: str) -> None:
    shading = OxmlElement("w:shd")
    shading.set(qn("w:val"), "clear")
    shading.set(qn("w:color"), "auto")
    shading.set(qn("w:fill"), fill)
    cell._tc.get_or_add_tcPr().append(shading)  # noqa: SLF001 - python-docx has no shading API


def _add_field(paragraph: Paragraph, instruction: str) -> None:
    """Insert a Word field (PAGE, NUMPAGES): Word fills in the number when it renders."""
    run = paragraph.add_run()
    for kind, text in (("begin", None), (None, instruction), ("separate", None), (None, "1"),
                       ("end", None)):  # fmt: skip
        if kind:
            element = OxmlElement("w:fldChar")
            element.set(qn("w:fldCharType"), kind)
        elif text == instruction:
            element = OxmlElement("w:instrText")
            element.set(qn("xml:space"), "preserve")
            element.text = f" {instruction} "
        else:
            element = OxmlElement("w:t")
            element.text = text
        run._r.append(element)  # noqa: SLF001


def _repeat_header(table: Table) -> None:
    """Mark the first row as a header row so Word repeats it on every page."""
    properties = table.rows[0]._tr.get_or_add_trPr()  # noqa: SLF001
    properties.append(OxmlElement("w:tblHeader"))


def _lay_out_row(row: _Row) -> None:
    """Keep a row on one page (a conflict version must not be cut in half) and size its columns."""
    row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))  # noqa: SLF001
    for cell, width in zip(row.cells, COLUMN_CM, strict=True):
        cell.width = Cm(width)


def _cite(event: Event, short: Mapping[str, str]) -> str:
    return f"[{short[event.source.doc_id]} {event.source.location}]"


def _people(events: list[Event], names: Mapping[str, str]) -> str:
    seen = [
        names.get(a.canonical_id, a.raw) if a.canonical_id else a.raw
        for event in events
        for a in event.actors
    ]
    return ", ".join(unique(seen))


def _source_cell(cell: _Cell, events: list[Event], short: Mapping[str, str]) -> None:
    first = True
    for event in events:
        paragraph = cell.paragraphs[0] if first else cell.add_paragraph()
        first = False
        paragraph.add_run(_cite(event, short) + " ")
        paragraph.add_run(f"“{_clean(event.source.quote)}”").italic = True


def _fill_row(
    table: Table,
    entry: ChronologyEntry,
    versions: list[Event],
    *,
    first_of_entry: bool,
    names: Mapping[str, str],
    short: Mapping[str, str],
) -> None:
    row = table.add_row()  # type: ignore[no-untyped-call]  # python-docx gap
    _lay_out_row(row)
    cells = row.cells
    cells[0].text = " vs ".join(unique([date_label(v.date) for v in versions]))
    event_cell = cells[1]
    lead = event_cell.paragraphs[0]
    if entry.status == "CONFLICT" and first_of_entry:
        lead.add_run(CONFLICT_LABEL).bold = True
        lead = event_cell.add_paragraph()
    lead.add_run(_clean("; ".join(unique([v.description for v in versions]))))
    if entry.status == "POSSIBLE_DUPLICATE" and entry.related_entry_ids:
        refs = ", ".join(f"#{r}" for r in entry.related_entry_ids)
        event_cell.add_paragraph().add_run(
            f"Possible duplicate of {refs}; kept separate."
        ).italic = True
    cells[2].text = _clean(_people(versions, names))
    _source_cell(cells[3], versions, short)
    fill = {"CONFLICT": CONFLICT_FILL, "POSSIBLE_DUPLICATE": DUPLICATE_FILL}.get(entry.status)
    if fill:
        for cell in cells:
            _shade(cell, fill)


def _bullets(document: DocumentObject, lines: list[str]) -> None:
    for line in lines or ["None."]:
        document.add_paragraph(_clean(line), style="List Bullet" if lines else None)


def build_document(
    chronology: Chronology,
    matter_name: str,
    now: datetime,
    names: Mapping[str, str],
    document_count: int,
) -> DocumentObject:
    """Assemble the Word document in memory (no file I/O, so it is easy to test)."""
    stamp = now.astimezone(UTC)
    document = Document()
    section = document.sections[0]
    section.orientation = WD_ORIENT.LANDSCAPE  # a four-column table needs the width
    section.page_width, section.page_height = Cm(29.7), Cm(21.0)
    for margin in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(section, margin, Cm(1.8))
    props = document.core_properties
    props.title = _clean(f"{matter_name} - chronology")
    props.author = "case-chronology"
    props.last_modified_by = "case-chronology"
    props.created = props.modified = stamp.replace(tzinfo=None)

    footer = section.footer.paragraphs[0]
    footer.add_run(f"{_clean(matter_name)} — Page ")
    _add_field(footer, "PAGE")
    footer.add_run(" of ")
    _add_field(footer, "NUMPAGES")

    document.add_heading(_clean(matter_name), level=0)
    document.add_paragraph("Chronology of events").runs[0].font.size = Pt(16)
    document.add_paragraph(f"Generated {fmt_date(stamp.date())} (UTC)")
    document.add_paragraph(f"Documents reviewed: {document_count}")
    document.add_paragraph().add_run(NOTICE).bold = True
    document.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    document.add_heading("How to read this chronology", level=1)
    legend = [
        f"{CONFLICT_LABEL}: sources give different dates for the same event. Every version is "
        "shown with its citation (rows shaded light red). Nothing has been chosen.",
        "POSSIBLE DUPLICATE: two entries may describe the same event, but the match was too weak "
        "to merge them. They stay separate and cross-reference each other (rows shaded amber).",
        "≈ (approximate): the source itself is not exact, for example “on or around 21 March”.",
        "⚠ (ambiguous): a numeric date such as 03/04/2024 that could be read day-first or "
        "month-first. The date shown is the reading used; check the source.",
    ]
    for line in legend:
        document.add_paragraph(line, style="List Bullet")

    document.add_heading("Chronology", level=1)
    dated = [e for e in chronology.entries if e.status != "UNDATED"]
    doc_ids = (
        {v.source.doc_id for e in chronology.entries for v in e.versions}
        | {f.doc_id for f in chronology.flagged}
        | {m.source.doc_id for m in chronology.undated_mentions}
    )
    short = short_ids(doc_ids)
    table = document.add_table(rows=1, cols=len(HEADER))
    table.style = "Table Grid"
    for cell, title in zip(table.rows[0].cells, HEADER, strict=True):
        cell.paragraphs[0].add_run(title).bold = True
    table.autofit = False
    _repeat_header(table)
    _lay_out_row(table.rows[0])
    for entry in dated:
        if entry.status == "CONFLICT":  # one row per version so each date has its own citation
            groups = [[v] for v in entry.versions]
        else:
            groups = [list(entry.versions)]
        for index, versions in enumerate(groups):
            _fill_row(table, entry, versions, first_of_entry=index == 0, names=names, short=short)
    if not dated:
        empty = table.add_row()
        _lay_out_row(empty)
        empty.cells[1].text = "No dated events"

    document.add_heading("Could not be dated", level=1)
    undated = [
        f"{_cite(v, short)} {v.description} — “{v.source.quote}”"
        for v in (e.versions[0] for e in chronology.entries if e.status == "UNDATED")
    ]
    undated += [
        f"[{short[m.source.doc_id]} {m.source.location}] “{m.source.quote}” "
        f"(relative date “{m.raw}”, not resolved)"
        for m in chronology.undated_mentions
    ]
    _bullets(document, undated)

    document.add_heading("Flagged content", level=1)
    document.add_paragraph(
        "Text that addresses an AI system. It was not followed and is excluded from the events."
    )
    _bullets(
        document,
        [
            f"[{short[f.doc_id]} {f.location}] “{f.quote}” — possible prompt injection. {f.note}"
            for f in chronology.flagged
        ],
    )

    document.add_heading("Source key", level=1)
    _bullets(document, [f"{short[d]}: {d}" for d in sorted(doc_ids)])
    return document


def _inside(path: Path, folder: Path) -> bool:
    return path.resolve().is_relative_to(folder.resolve())


def export(
    chronology: Chronology,
    matter_name: str,
    output_dir: Path,
    now: datetime,
    *,
    names: Mapping[str, str],
    document_count: int,
) -> Path:
    """Write the chronology to a new .docx in `output_dir` and return its path."""
    if not output_dir.is_dir():
        raise CaseError("INTERNAL", "output directory unavailable")
    folder = output_dir.resolve()
    document = build_document(chronology, matter_name, now, names, document_count)
    base = f"{slugify(matter_name)}-chronology-{now.astimezone(UTC):%Y%m%d-%H%M%S}"

    fd, temp_name = tempfile.mkstemp(dir=folder, prefix=".export-", suffix=".tmp")
    os.close(fd)
    temp = Path(temp_name)
    final: Path | None = None
    try:
        document.save(str(temp))
        for counter in range(1, 1000):
            candidate = folder / (f"{base}.docx" if counter == 1 else f"{base}-{counter}.docx")
            try:
                # "x" = create exclusively: fails if the name is taken, so we never overwrite
                # (and two exports in the same second cannot pick the same name).
                with candidate.open("x"):
                    pass
            except FileExistsError:
                continue
            final = candidate
            break
        if final is None or not _inside(final, folder):
            raise CaseError("INTERNAL", "could not create the export file")
        os.replace(temp, final)  # atomic: the finished file appears in one step
        return final
    except BaseException:
        if final is not None:  # remove our empty placeholder; never touch a pre-existing file
            with contextlib.suppress(OSError):
                if final.stat().st_size == 0:
                    final.unlink()
        raise
    finally:
        with contextlib.suppress(OSError):
            temp.unlink()
