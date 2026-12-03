from pathlib import Path

import pytest

from case_chronology.domain.errors import CaseError
from case_chronology.infra.cast_loader import load_cast

CASE = Path(__file__).resolve().parents[2] / "sample_case"


def test_sample_cast() -> None:
    cast = load_cast(CASE)
    assert [m.kind for m in cast.members].count("person") == 5
    assert [m.kind for m in cast.members].count("organisation") == 4
    feld = next(m for m in cast.members if m.canonical_id == "marcus_feld")
    assert "Marcus Feldt" in feld.aliases


def test_missing_file_is_empty(tmp_path: Path) -> None:
    assert load_cast(tmp_path).members == []


@pytest.mark.parametrize(
    "content", ["people: [unclosed", "people: [{name: x}]", "- just\n- a list"]
)
def test_invalid_file_is_safe_internal_error(tmp_path: Path, content: str) -> None:
    (tmp_path / "cast.yaml").write_text(content, encoding="utf-8")
    with pytest.raises(CaseError) as exc:
        load_cast(tmp_path)
    assert exc.value.code == "INTERNAL"
    assert str(tmp_path) not in exc.value.message
