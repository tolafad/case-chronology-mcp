import csv
import random
from datetime import date

import pytest
from helpers import ev

from case_chronology.domain.chronology.builder import build, build_case_chronology
from case_chronology.domain.chronology.render_csv import COLUMNS, guard, render_csv
from case_chronology.domain.chronology.render_md import CONFLICT_LABEL, render_markdown
from case_chronology.domain.extraction.events import verify_quote
from case_chronology.domain.models import Cast, Chronology, LoadedDocument

STAMP = "2026-12-03 00:00 UTC"


@pytest.fixture(scope="module")
def names(sample_cast: Cast) -> dict[str, str]:
    return {m.canonical_id: m.name for m in sample_cast.members}


@pytest.fixture(scope="module")
def chron(sample_docs: list[LoadedDocument], sample_cast: Cast) -> Chronology:
    return build_case_chronology(sample_docs, sample_cast, "DMY", 88, 30)


@pytest.fixture(scope="module")
def md(chron: Chronology, names: dict[str, str]) -> str:
    return render_markdown(chron, names, 14, STAMP)


def table_rows(markdown: str) -> list[str]:
    return [ln for ln in markdown.splitlines() if ln.startswith("| ") and ln[2] != "-"][1:]


def test_header_and_sections(md: str) -> None:
    lines = md.splitlines()
    assert lines[0] == "# Chronology (draft for lawyer review)"
    assert "14 documents · generated 2026-12-03 00:00 UTC" in md
    for heading in (
        "## Conflicts needing review",
        "## Possible duplicates",
        "## Could not be dated",
        "## Flagged content",
    ):
        assert heading in md


def test_conflict_label_marks_exactly_the_two_conflict_rows(md: str) -> None:
    flagged = [r for r in table_rows(md) if CONFLICT_LABEL in r]
    assert len(flagged) == 2
    assert any("14 Mar 2024 vs ≈ 21 Mar 2024" in r for r in flagged)
    assert any("30 Apr 2024 vs 7 May 2024" in r for r in flagged)
    assert md.count(CONFLICT_LABEL) == 4  # table row + section line for each conflict
    assert CONFLICT_LABEL == "CONFLICT – needs lawyer review"


def test_conflict_section_shows_every_version_with_citation_and_quote(md: str) -> None:
    section = md.split("## Conflicts needing review")[1].split("## Possible duplicates")[0]
    assert "[D05 p1 L4]" in section and "[D06 L45]" in section
    assert "Execution date: 14/03/2024" in section
    assert "on or around 21 March 2024" in section
    assert "[D13 L24]" in section and "[D14 L12]" in section


def test_flags_for_ambiguous_and_approximate_dates(md: str) -> None:
    assert any("3 Apr 2024 ⚠" in r for r in table_rows(md))
    assert any("≈ 21 Mar 2024" in r for r in table_rows(md))
    assert "Date format ambiguous: read as 3 Apr 2024; could be 4 Mar 2024" in md


def test_undated_and_flagged_sections(md: str) -> None:
    undated = md.split("## Could not be dated")[1].split("## Flagged content")[0]
    assert "[D07 L1]" in undated and "relative date “this morning”, not resolved" in undated
    flagged = md.split("## Flagged content")[1].split("## Source key")[0]
    assert "[D12 L21]" in flagged and "not followed" in flagged
    assert not any("2 May 2024" in r for r in table_rows(md))


def test_source_key_maps_short_ids_to_documents(md: str) -> None:
    assert "- D05: `D05_bank_transfer_note`" in md


def test_notes_use_short_ids(md: str) -> None:
    assert "D05 and D06 matched: same amount GBP 2,400,000.00." in md


def test_pipes_newlines_and_html_are_escaped() -> None:
    nasty = ev("A", description="pay | now\nsecond line", quote="<script>x</script> | y")
    out = render_markdown(build([nasty], [], [], 30), {}, 1, STAMP)
    row = table_rows(out)[0]
    assert "pay \\| now second line" in row and "\n" not in row
    assert "<script>" not in out


def test_html_in_quotes_is_neutralised_in_sections() -> None:
    a = ev("A", when=date(2024, 3, 14), quote="<b>Execution</b> | 14/03/2024")
    b = ev("B", when=date(2024, 3, 21), quote="a & b")
    out = render_markdown(build([a, b], [], [], 30), {}, 2, STAMP)
    assert "<b>" not in out and "&lt;b&gt;Execution&lt;/b&gt; \\| 14/03/2024" in out
    assert "a &amp; b" in out


def test_empty_chronology_renders_cleanly() -> None:
    out = render_markdown(build([], [], [], 30), {}, 0, STAMP)
    assert "No dated events" in out and out.count("None.") >= 4


def test_markdown_is_deterministic_when_input_is_shuffled(
    sample_docs: list[LoadedDocument], sample_cast: Cast, names: dict[str, str], md: str
) -> None:
    docs = list(sample_docs)
    random.Random(7).shuffle(docs)  # noqa: S311 - deterministic test shuffle, not crypto
    again = build_case_chronology(docs, sample_cast, "DMY", 88, 30)
    assert render_markdown(again, names, 14, STAMP) == md


# ---- CSV ------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def csv_text(chron: Chronology, names: dict[str, str]) -> str:
    return render_csv(chron, names)


def test_csv_round_trips_with_one_row_per_version(csv_text: str, chron: Chronology) -> None:
    rows = list(csv.reader(csv_text.splitlines(keepends=True)))
    assert tuple(rows[0]) == COLUMNS
    assert len(rows) - 1 == sum(len(e.versions) for e in chron.entries)
    assert all(len(r) == len(COLUMNS) for r in rows)
    assert csv_text.endswith("\r\n")  # RFC 4180


def test_csv_conflict_rows_carry_all_fields(csv_text: str) -> None:
    rows = list(csv.DictReader(csv_text.splitlines(keepends=True)))
    conflict = [r for r in rows if r["status"] == "CONFLICT" and r["doc_id"].startswith("D0")]
    d05 = next(r for r in conflict if r["doc_id"].startswith("D05"))
    assert (d05["date"], d05["date_raw"], d05["amount_minor"], d05["currency"]) == (
        "2024-03-14",
        "14/03/2024",
        "240000000",
        "GBP",
    )
    assert d05["conflict_fields"] == "date" and d05["location"] == "p1 L4"
    d06 = next(r for r in conflict if r["doc_id"].startswith("D06"))
    assert d06["approximate"] == "true" and d06["precision"] == "day"
    assert "Marcus Feld" in d06["people"].split(";")


def test_every_csv_quote_verifies_against_its_document(
    csv_text: str, sample_docs: list[LoadedDocument]
) -> None:
    text_of = {d.doc_id: "\n".join(d.pages) for d in sample_docs}
    for row in csv.DictReader(csv_text.splitlines(keepends=True)):
        quote = row["quote"]
        if quote[:1] == "'" and quote[1:2] in "=+-@":  # undo the spreadsheet guard
            quote = quote[1:]
        assert verify_quote(text_of[row["doc_id"]], quote), row["doc_id"]


@pytest.mark.parametrize("cell", ["=SUM(A1:A2)", "+1", "-1", "@cmd", "\tx", "\rx"])
def test_formula_guard_prefixes_risky_cells(cell: str) -> None:
    assert guard(cell) == "'" + cell


def test_formula_guard_leaves_normal_cells() -> None:
    assert guard("Payment") == "Payment" and guard("2024-03-14") == "2024-03-14"
    assert guard("") == ""


def test_description_starting_with_formula_is_escaped_in_the_file() -> None:
    chron = build([ev("A", description="=SUM(1,1)")], [], [], 30)
    (_, row) = list(csv.reader(render_csv(chron, {}).splitlines(keepends=True)))
    assert row[COLUMNS.index("description")] == "'=SUM(1,1)"


def test_csv_is_deterministic_when_input_is_shuffled(
    sample_docs: list[LoadedDocument], sample_cast: Cast, names: dict[str, str], csv_text: str
) -> None:
    docs = list(sample_docs)
    random.Random(11).shuffle(docs)  # noqa: S311 - deterministic test shuffle, not crypto
    again = build_case_chronology(docs, sample_cast, "DMY", 88, 30)
    assert render_csv(again, names) == csv_text
