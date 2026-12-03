from pathlib import Path

import pytest
from pydantic import ValidationError

from case_chronology.config import Settings


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    # pytest fixture ~ JUnit @BeforeEach: start each test with no CASE_* variables.
    import os

    for key in list(os.environ):
        if key.startswith("CASE_"):
            monkeypatch.delenv(key)


def test_loads_from_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("CASE_ROOT", str(tmp_path))
    monkeypatch.setenv("CASE_MAX_FILE_MB", "5")
    monkeypatch.setenv("CASE_DATE_ORDER", "MDY")
    s = Settings()  # type: ignore[call-arg]  # root comes from the environment
    assert s.root == tmp_path.resolve()
    assert s.max_file_mb == 5
    assert s.date_order == "MDY"
    assert s.allow_write is False
    assert s.match_window_days == 30
    assert s.name_match_threshold == 88
    assert s.audit_log == Path("logs") / "audit.jsonl"


def test_missing_root_fails() -> None:
    with pytest.raises(ValidationError):
        Settings()  # type: ignore[call-arg]


def test_nonexistent_root_fails(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("CASE_ROOT", str(tmp_path / "nope"))
    with pytest.raises(ValidationError):
        Settings()  # type: ignore[call-arg]


def test_root_that_is_a_file_fails(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    f = tmp_path / "file.txt"
    f.write_text("x")
    monkeypatch.setenv("CASE_ROOT", str(f))
    with pytest.raises(ValidationError):
        Settings()  # type: ignore[call-arg]


def test_allow_write_requires_output_dir(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    case, out = tmp_path / "case", tmp_path / "out"
    case.mkdir()
    out.mkdir()
    monkeypatch.setenv("CASE_ROOT", str(case))
    monkeypatch.setenv("CASE_ALLOW_WRITE", "true")
    with pytest.raises(ValidationError):
        Settings()  # type: ignore[call-arg]
    monkeypatch.setenv("CASE_OUTPUT_DIR", str(out))
    assert Settings().allow_write is True  # type: ignore[call-arg]


def test_output_dir_must_exist_and_be_a_directory(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    case = tmp_path / "case"
    case.mkdir()
    monkeypatch.setenv("CASE_ROOT", str(case))
    monkeypatch.setenv("CASE_ALLOW_WRITE", "true")
    monkeypatch.setenv("CASE_OUTPUT_DIR", str(tmp_path / "missing"))
    with pytest.raises(ValidationError, match="existing directory") as exc:
        Settings()  # type: ignore[call-arg]
    assert str(tmp_path) not in str(exc.value)  # paths are never echoed
    (tmp_path / "file").write_text("x")
    monkeypatch.setenv("CASE_OUTPUT_DIR", str(tmp_path / "file"))
    with pytest.raises(ValidationError, match="existing directory"):
        Settings()  # type: ignore[call-arg]


@pytest.mark.parametrize("where", ["root", "root/exports", "root/../root/exports"])
def test_output_dir_inside_root_is_rejected(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, where: str
) -> None:
    root = tmp_path / "root"
    (root / "exports").mkdir(parents=True)
    monkeypatch.setenv("CASE_ROOT", str(root))
    monkeypatch.setenv("CASE_ALLOW_WRITE", "true")
    monkeypatch.setenv("CASE_OUTPUT_DIR", str(tmp_path / where))
    with pytest.raises(ValidationError, match="must not be inside root"):
        Settings()  # type: ignore[call-arg]


def test_output_dir_is_not_checked_while_writing_is_off(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CASE_ROOT", str(tmp_path))
    monkeypatch.setenv("CASE_OUTPUT_DIR", str(tmp_path / "anywhere"))
    assert Settings().allow_write is False  # type: ignore[call-arg]


@pytest.mark.parametrize(
    ("var", "value"),
    [
        ("CASE_MAX_FILE_MB", "0"),
        ("CASE_MAX_FILE_MB", "101"),
        ("CASE_MATCH_WINDOW_DAYS", "-1"),
        ("CASE_MATCH_WINDOW_DAYS", "366"),
        ("CASE_NAME_MATCH_THRESHOLD", "49"),
        ("CASE_NAME_MATCH_THRESHOLD", "101"),
        ("CASE_DATE_ORDER", "YMD"),
    ],
)
def test_out_of_range_values_fail(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, var: str, value: str
) -> None:
    monkeypatch.setenv("CASE_ROOT", str(tmp_path))
    monkeypatch.setenv(var, value)
    with pytest.raises(ValidationError):
        Settings()  # type: ignore[call-arg]


def test_log_level_default_and_validation(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("CASE_ROOT", str(tmp_path))
    assert Settings().log_level == "INFO"  # type: ignore[call-arg]
    monkeypatch.setenv("CASE_LOG_LEVEL", "LOUD")
    with pytest.raises(ValidationError):
        Settings()  # type: ignore[call-arg]
