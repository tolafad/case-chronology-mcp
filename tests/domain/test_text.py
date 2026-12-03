import pytest

from case_chronology.domain.errors import CaseError
from case_chronology.domain.text import join_pages, paginate


def _all_pages(text: str, size: int) -> list[str]:
    _, total = paginate(text, 1, size)
    return [paginate(text, p, size)[0] for p in range(1, total + 1)]


def test_empty_document_has_one_empty_page() -> None:
    assert paginate("", 1, 500) == ("", 1)


def test_short_text_single_page() -> None:
    assert paginate("hello", 1, 500) == ("hello", 1)


def test_pages_reassemble_exactly() -> None:
    text = "".join(f"line {i} " + "x" * (i % 37) + "\n" for i in range(200))
    pages = _all_pages(text, 500)
    assert len(pages) > 1
    assert "".join(pages) == text
    assert all(len(p) <= 500 for p in pages)


def test_breaks_at_newline_in_last_fifth() -> None:
    text = "a" * 450 + "\n" + "b" * 200  # newline at index 450, inside the last 20% of 500
    first, total = paginate(text, 1, 500)
    assert first == "a" * 450 + "\n"
    assert total == 2


def test_hard_break_when_no_newline_in_zone() -> None:
    text = "a" * 1200
    assert [len(p) for p in _all_pages(text, 500)] == [500, 500, 200]


def test_newline_before_zone_is_ignored() -> None:
    text = "a" * 100 + "\n" + "b" * 600  # newline at 100: outside the last 20%
    assert len(paginate(text, 1, 500)[0]) == 500


@pytest.mark.parametrize("page", [0, -1, 3])
def test_out_of_range_page(page: int) -> None:
    with pytest.raises(CaseError) as exc:
        paginate("a" * 600, page, 500)
    assert exc.value.code == "INVALID_INPUT"


def test_join_pages_markers() -> None:
    assert join_pages(["one", "two"]) == "[Page 1]\n\none\n\n[Page 2]\n\ntwo"
