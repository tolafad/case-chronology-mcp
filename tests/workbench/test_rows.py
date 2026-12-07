"""Parsing build_chronology output into rows."""

import csv
import io

import pytest

from workbench.rows import COLUMNS, OutputFormatError, parse_entries, section


def make_csv(*rows: dict[str, str]) -> str:
    sink = io.StringIO(newline="")
    writer = csv.writer(sink, lineterminator="\r\n")
    writer.writerow(COLUMNS)
    for row in rows:
        base = dict.fromkeys(COLUMNS, "") | {"entry_id": "e1", "status": "OK"}
        writer.writerow([(base | row)[c] for c in COLUMNS])
    return sink.getvalue()


def test_guarded_cells_commas_quotes_and_newlines_survive() -> None:
    quote = 'line one,\r\nhe said "no"\nline three'
    (entry,) = parse_entries(
        make_csv({"description": "'=SUM(A1)", "quote": quote, "date_raw": "'- 3 May"})
    )
    version = entry.versions[0]
    assert version.description == "=SUM(A1)"
    assert version.date_raw == "- 3 May"
    assert version.source.quote == quote


def test_an_ordinary_leading_apostrophe_is_kept() -> None:
    (entry,) = parse_entries(make_csv({"description": "'quoted' words"}))
    assert entry.versions[0].description == "'quoted' words"


def test_versions_are_grouped_in_order_and_fields_typed() -> None:
    entries = parse_entries(
        make_csv(
            {"status": "CONFLICT", "doc_id": "A", "conflict_fields": "date", "date": "2024-03-14",
             "people": "X;Y", "amount_minor": "240000000", "currency": "GBP", "ambiguous": "true"},
            {"entry_id": "e2"},
            {"status": "CONFLICT", "doc_id": "B", "date": "2024-03-21"},
        )
    )  # fmt: skip
    assert [e.entry_id for e in entries] == ["e1", "e2"]
    first = entries[0]
    assert [v.source.doc_id for v in first.versions] == ["A", "B"]
    assert first.conflict_fields == ["date"]
    assert first.versions[0].people == ["X", "Y"]
    assert first.versions[0].amount_minor == 240_000_000
    assert (first.versions[0].ambiguous, first.versions[1].ambiguous) == (True, False)
    assert entries[1].versions[0].date is None


@pytest.mark.parametrize(
    "text",
    [
        "",
        "a,b,c\r\n",
        ",".join(COLUMNS) + "\r\nonly,two\r\n",
        make_csv({"amount_minor": "lots"}),
    ],
)
def test_unexpected_csv_fails_instead_of_showing_part_of_it(text: str) -> None:
    with pytest.raises(OutputFormatError):
        parse_entries(text)


def test_section_cuts_one_heading_and_undoes_escaping() -> None:
    md = "## A\n\n- x &lt;b&gt; \\| y ## Flagged content\n\n## B\n\n- other\n"
    assert section(md, "A") == "- x <b> | y ## Flagged content"
    with pytest.raises(OutputFormatError):
        section(md, "Flagged content")
