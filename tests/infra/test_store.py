import os
from pathlib import Path

import pytest

from case_chronology.config import Settings
from case_chronology.domain.errors import CaseError
from case_chronology.infra.store import LocalDocumentSource

CASE = Path(__file__).resolve().parents[2] / "sample_case"


def _source(root: Path, **kw: object) -> LocalDocumentSource:
    return LocalDocumentSource(Settings(root=root, **kw))  # type: ignore[arg-type]


def _code(exc: pytest.ExceptionInfo[CaseError]) -> str:
    return exc.value.code


def test_sample_case_indexes_14_documents() -> None:
    ids = _source(CASE).list_ids()
    assert len(ids) == 14
    assert "cast" not in ids
    assert ids[0].startswith("D01") and ids[-1].startswith("D14")


def test_skips_hidden_unsupported_and_bad_stems(tmp_path: Path) -> None:
    (tmp_path / ".hidden.txt").write_text("x")
    (tmp_path / "notes.docx").write_text("x")
    (tmp_path / "bad name.txt").write_text("x")
    (tmp_path / "ok_1.TXT").write_text("x")  # suffix is case-insensitive
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "nested.txt").write_text("x")  # not recursive
    assert _source(tmp_path).list_ids() == ["ok_1"]


def test_duplicate_stems_fail_at_startup_without_path(tmp_path: Path) -> None:
    (tmp_path / "X.md").write_text("a")
    (tmp_path / "X.txt").write_text("b")
    with pytest.raises(CaseError) as exc:
        _source(tmp_path)
    assert exc.value.code == "INTERNAL"
    assert "X" in exc.value.message
    assert str(tmp_path) not in exc.value.message


@pytest.mark.parametrize(
    "bad",
    ["../x", "..\\x", "%2e%2e%2fx", "C:\\Windows\\win.ini", "/etc/passwd", "D01.md", "", "a" * 65],
)
def test_invalid_ids(bad: str) -> None:
    with pytest.raises(CaseError) as exc:
        _source(CASE).get(bad)
    assert exc.value.code == "INVALID_INPUT"


def test_unknown_id() -> None:
    with pytest.raises(CaseError) as exc:
        _source(CASE).get("nope")
    assert exc.value.code == "DOC_NOT_FOUND"


def test_oversized_file(tmp_path: Path) -> None:
    (tmp_path / "big.txt").write_bytes(b"a" * int(1.5 * 1024 * 1024))
    src = _source(tmp_path, max_file_mb=1)
    with pytest.raises(CaseError) as exc:
        src.get("big")
    assert exc.value.code == "FILE_TOO_LARGE"
    assert str(tmp_path) not in exc.value.message


def test_symlink_pointing_outside_is_not_indexed_and_refused(tmp_path: Path) -> None:
    root, outside = tmp_path / "root", tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    (outside / "secret.txt").write_text("secret")
    (root / "ok.txt").write_text("fine")
    try:
        (root / "link.txt").symlink_to(outside / "secret.txt")
    except OSError:
        pytest.skip("symlink creation not permitted on this machine")
    src = _source(root)
    assert src.list_ids() == ["ok"]
    with pytest.raises(CaseError) as exc:
        src.get("link")
    assert exc.value.code == "DOC_NOT_FOUND"


def test_symlink_swapped_in_after_indexing_is_refused(tmp_path: Path) -> None:
    root, outside = tmp_path / "root", tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    (outside / "secret.txt").write_text("secret")
    (root / "doc.txt").write_text("fine")
    src = _source(root)
    (root / "doc.txt").unlink()
    try:
        (root / "doc.txt").symlink_to(outside / "secret.txt")
    except OSError:
        pytest.skip("symlink creation not permitted on this machine")
    with pytest.raises(CaseError) as exc:
        src.get("doc")
    assert exc.value.code == "DOC_NOT_FOUND"


def test_file_deleted_after_indexing(tmp_path: Path) -> None:
    f = tmp_path / "gone.txt"
    f.write_text("x")
    src = _source(tmp_path)
    f.unlink()
    with pytest.raises(CaseError) as exc:
        src.get("gone")
    assert exc.value.code == "DOC_NOT_FOUND"


def test_pdf_d05_one_page() -> None:
    src = _source(CASE)
    doc = src.get("D05_bank_transfer_note")
    assert doc.file_type == "pdf"
    assert len(doc.pages) == 1
    assert "Execution date: 14/03/2024" in doc.pages[0]


def test_text_decoding_and_newlines(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_bytes(b"line1\r\nline2\rline3\n\xff")
    doc = _source(tmp_path).get("a")
    assert doc.pages == ["line1\nline2\nline3\n\ufffd"]
    assert doc.file_type == "txt"


def test_cache_reuses_and_refreshes_on_change(tmp_path: Path) -> None:
    f = tmp_path / "a.txt"
    f.write_text("one")
    src = _source(tmp_path)
    first = src.get("a")
    assert src.get("a") is first
    f.write_text("two!")
    os.utime(f, ns=(1, first.size_bytes + 10**12))  # force a different mtime_ns
    assert src.get("a").pages == ["two!"]


def test_corrupt_pdf_is_safe_internal_error(tmp_path: Path) -> None:
    (tmp_path / "bad.pdf").write_bytes(b"not a pdf")
    with pytest.raises(CaseError) as exc:
        _source(tmp_path).get("bad")
    assert (exc.value.code, exc.value.message) == ("INTERNAL", "could not read document")


def test_satisfies_document_source_port() -> None:
    from case_chronology.domain.ports import DocumentSource

    source: DocumentSource = _source(CASE)  # mypy-checked structurally in editors/CI
    assert source.list_ids()[0].startswith("D01")
    assert source.get(source.list_ids()[0]).pages
