import hashlib
import zipfile
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from docx import Document

from case_chronology.domain.chronology.builder import build, build_case_chronology
from case_chronology.domain.errors import CaseError
from case_chronology.domain.models import (
    Cast,
    Chronology,
    ChronologyEntry,
    Event,
    EventDate,
    LoadedDocument,
    SourceRef,
)
from case_chronology.infra.export_docx import (
    CONFLICT_FILL,
    DUPLICATE_FILL,
    NOTICE,
    export,
    slugify,
)


def ev(doc: str, *, description: str = "Something happened", quote: str = "a quote") -> Event:
    """A minimal dated event (tests/domain/chronology/helpers.py is not importable from here)."""
    return Event(
        event_id=f"{doc}-L1",
        date=EventDate(value=date(2024, 3, 14), precision="day", raw="14/03/2024"),
        event_type="OTHER",
        description=description,
        source=SourceRef(doc_id=doc, location="L1", quote=quote),
    )


NOW = datetime(2026, 12, 3, 9, 30, 15, tzinfo=UTC)
CONFLICT = "CONFLICT – needs lawyer review"


@pytest.fixture(scope="module")
def chron(sample_docs: list[LoadedDocument], sample_cast: Cast) -> Chronology:
    return build_case_chronology(sample_docs, sample_cast, "DMY", 88, 30)


@pytest.fixture(scope="module")
def names(sample_cast: Cast) -> dict[str, str]:
    return {m.canonical_id: m.name for m in sample_cast.members}


def do_export(
    chron: Chronology, names: dict[str, str], out: Path, matter: str = "Brightwater v Feld"
) -> Path:
    return export(chron, matter, out, NOW, names=names, document_count=14)


@pytest.fixture(scope="module")
def exported(chron: Chronology, names: dict[str, str], tmp_path_factory: pytest.TempPathFactory):  # type: ignore[no-untyped-def]
    out = tmp_path_factory.mktemp("exports")
    return out, do_export(chron, names, out)


def test_file_lands_inside_output_dir_with_a_clean_name(exported) -> None:  # type: ignore[no-untyped-def]
    out, path = exported
    assert path.parent == out.resolve()
    assert path.name == "brightwater-v-feld-chronology-20261203-093015.docx"
    assert [p.name for p in out.iterdir()] == [path.name]  # no temp files left behind
    assert zipfile.is_zipfile(path)


def test_title_page_and_notice(exported) -> None:  # type: ignore[no-untyped-def]
    texts = [p.text for p in Document(str(exported[1])).paragraphs]
    assert "Brightwater v Feld" in texts
    assert "Chronology of events" in texts
    assert "Generated 3 Dec 2026 (UTC)" in texts
    assert "Documents reviewed: 14" in texts
    assert NOTICE in texts


def test_table_header_repeats_and_has_the_four_columns(exported) -> None:  # type: ignore[no-untyped-def]
    table = Document(str(exported[1])).tables[0]
    assert [c.text for c in table.rows[0].cells] == ["Date", "Event", "People", "Source"]
    assert "w:tblHeader" in table.rows[0]._tr.xml  # Word repeats this row on every page


def test_rows_never_split_across_pages_and_columns_are_sized(exported) -> None:  # type: ignore[no-untyped-def]
    table = Document(str(exported[1])).tables[0]
    assert all("w:cantSplit" in r._tr.xml for r in table.rows)
    widths = [c.width for c in table.rows[1].cells]
    assert widths[0] < widths[1] and widths[0] is not None  # Date is the narrow column


def test_t2_conflict_rows_are_red_with_one_label(exported) -> None:  # type: ignore[no-untyped-def]
    table = Document(str(exported[1])).tables[0]
    red = [r for r in table.rows if f'w:fill="{CONFLICT_FILL}"' in r.cells[0]._tc.xml]
    assert len(red) == 4  # two conflicts x two versions
    assert [CONFLICT in r.cells[1].text for r in red] == [True, False, True, False]
    t2 = [r for r in red if "GBP 2,400,000" in r.cells[1].text]
    assert [r.cells[0].text for r in t2] == ["14 Mar 2024", "≈ 21 Mar 2024"]
    assert "[D05 p1 L4]" in t2[0].cells[3].text and "[D06 L45]" in t2[1].cells[3].text
    quote_run = t2[0].cells[3].paragraphs[0].runs[1]
    assert quote_run.italic and "Execution date: 14/03/2024" in quote_run.text
    first_label = t2[0].cells[1].paragraphs[0].runs[0]
    assert first_label.bold and first_label.text == CONFLICT


def test_non_conflict_rows_are_not_shaded(exported) -> None:  # type: ignore[no-untyped-def]
    table = Document(str(exported[1])).tables[0]
    plain = [r for r in table.rows[1:] if "w:shd" not in r.cells[0]._tc.xml]
    assert len(plain) == 13 - 2  # 13 dated entries, minus the two conflicts


def sections(path: Path) -> dict[str, str]:
    """Map each heading to the text under it."""
    found: dict[str, list[str]] = {}
    current = ""
    for p in Document(str(path)).paragraphs:
        if p.style is not None and p.style.name == "Heading 1":
            current = p.text
            found[current] = []
        elif current:
            found[current].append(p.text)
    return {k: "\n".join(v) for k, v in found.items()}


def test_undated_and_flagged_sections(exported) -> None:  # type: ignore[no-untyped-def]
    parts = sections(exported[1])
    assert "[D07 L1]" in parts["Could not be dated"]
    assert "[D12 L21]" in parts["Flagged content"]
    assert "possible prompt injection" in parts["Flagged content"]
    assert "D12_memo_internal_note" in parts["Source key"]
    assert "How to read this chronology" in parts
    legend = parts["How to read this chronology"]
    for term in (CONFLICT, "POSSIBLE DUPLICATE", "≈", "⚠"):
        assert term in legend


def test_footer_has_matter_name_and_page_fields(exported) -> None:  # type: ignore[no-untyped-def]
    footer = Document(str(exported[1])).sections[0].footer
    xml = footer.paragraphs[0]._p.xml
    assert "Brightwater v Feld — Page " in footer.paragraphs[0].text
    assert " PAGE " in xml and " NUMPAGES " in xml


def test_hostile_matter_name_stays_inside_output_dir(
    chron: Chronology, names: dict[str, str], tmp_path: Path
) -> None:
    out = tmp_path / "out"
    out.mkdir()
    path = do_export(chron, names, out, "../../evil")
    assert path.parent == out.resolve() and path.name.startswith("evil-chronology-")
    assert not (tmp_path / "evil-chronology-20261203-093015.docx").exists()
    assert "../../evil" in [p.text for p in Document(str(path)).paragraphs]  # text only


def test_same_second_exports_never_overwrite(
    chron: Chronology, names: dict[str, str], tmp_path: Path
) -> None:
    first = do_export(chron, names, tmp_path)
    digest = hashlib.sha256(first.read_bytes()).hexdigest()
    second = do_export(chron, names, tmp_path)
    third = do_export(chron, names, tmp_path)
    assert len({first, second, third}) == 3
    assert second.name.endswith("-2.docx") and third.name.endswith("-3.docx")
    assert hashlib.sha256(first.read_bytes()).hexdigest() == digest
    assert all(zipfile.is_zipfile(p) for p in (first, second, third))


def test_content_is_deterministic_for_a_fixed_now(
    chron: Chronology, names: dict[str, str], tmp_path: Path
) -> None:
    for sub in ("a", "b"):
        (tmp_path / sub).mkdir()
    one = do_export(chron, names, tmp_path / "a")
    two = do_export(chron, names, tmp_path / "b")
    for part in ("word/document.xml", "word/footer1.xml", "docProps/core.xml"):
        with zipfile.ZipFile(one) as z1, zipfile.ZipFile(two) as z2:
            assert z1.read(part) == z2.read(part), part


def test_missing_output_dir_is_an_error(
    chron: Chronology, names: dict[str, str], tmp_path: Path
) -> None:
    with pytest.raises(CaseError) as exc:
        do_export(chron, names, tmp_path / "nope")
    assert exc.value.code == "INTERNAL" and str(tmp_path) not in exc.value.message


def test_control_characters_in_document_text_do_not_break_the_export(
    names: dict[str, str], tmp_path: Path
) -> None:
    nasty = ev("D90", description="bad\x07char\x00", quote="q\x0b\x1fx")
    path = do_export(build([nasty], [], [], 30), names, tmp_path)
    text = "\n".join(c.text for r in Document(str(path)).tables[0].rows for c in r.cells)
    assert "badchar" in text and "\x07" not in text


def test_possible_duplicate_rows_are_amber_and_cross_referenced(
    names: dict[str, str], tmp_path: Path
) -> None:
    entry = ChronologyEntry(
        entry_id="aaa111",
        status="POSSIBLE_DUPLICATE",
        sort_date=date(2024, 3, 14),
        versions=[ev("D90")],
        related_entry_ids=["bbb222"],
    )
    path = do_export(Chronology(entries=[entry]), names, tmp_path)
    row = Document(str(path)).tables[0].rows[1]
    assert f'w:fill="{DUPLICATE_FILL}"' in row.cells[0]._tc.xml
    assert "Possible duplicate of #bbb222" in row.cells[1].text


def test_empty_chronology_still_exports(names: dict[str, str], tmp_path: Path) -> None:
    path = do_export(build([], [], [], 30), names, tmp_path)
    parts = sections(path)
    assert parts["Could not be dated"].strip() == "None."
    assert "No dated events" in Document(str(path)).tables[0].rows[1].cells[1].text


@pytest.mark.parametrize(
    ("name", "slug"),
    [
        ("Brightwater Holdings Ltd v Feld & Others", "brightwater-holdings-ltd-v-feld-others"),
        ("../../evil", "evil"),
        ("C:\\Windows\\system32", "c-windows-system32"),
        ("€€€ ???", "matter"),
        ("   ", "matter"),
        ("a" * 100, "a" * 60),
        ("ab-" * 30, ("ab-" * 20)[:60].strip("-")),
    ],
)
def test_slugify(name: str, slug: str) -> None:
    assert slugify(name) == slug
    assert 1 <= len(slug) <= 60
