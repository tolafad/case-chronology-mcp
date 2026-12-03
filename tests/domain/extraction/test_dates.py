from datetime import date

import pytest

from case_chronology.domain.extraction.dates import find_dates, find_relative


def one(text: str, order: str = "DMY"):  # type: ignore[no-untyped-def]
    found = find_dates(text, order)
    assert len(found) == 1, found
    return found[0]


@pytest.mark.parametrize(
    "text",
    [
        "14 March 2024", "14 Mar 2024", "14th March 2024", "March 14, 2024", "March 14th 2024",
        "2024-03-14", "14/03/2024", "14.03.2024", "14-03-2024", "Thursday, 14 March 2024",
        "thursday 14 march 2024", "14 MARCH 2024", "Mar. 14, 2024",
    ],
)  # fmt: skip
def test_day_precision_formats(text: str) -> None:
    d = one(f"signed on {text}.").event_date
    assert (d.value, d.precision, d.ambiguous, d.approximate) == (
        date(2024, 3, 14),
        "day",
        False,
        False,
    )
    assert d.resolved_from == "explicit"


def test_raw_and_positions() -> None:
    text = "See 14 March 2024 for details"
    m = one(text)
    assert text[m.start : m.end] == m.raw == "14 March 2024"


@pytest.mark.parametrize(
    ("text", "value"), [("March 2024", date(2024, 3, 1)), ("Mar 2024", date(2024, 3, 1))]
)
def test_month_precision(text: str, value: date) -> None:
    d = one(f"in {text} we met").event_date
    assert (d.value, d.precision) == (value, "month")


@pytest.mark.parametrize("text", ["in 2024", "during 2024", "In 2024"])
def test_year_precision(text: str) -> None:
    d = one(f"It happened {text}.").event_date
    assert (d.value, d.precision) == (date(2024, 1, 1), "year")


def test_d05_not_ambiguous() -> None:
    d = one("Execution date: 14/03/2024").event_date
    assert d.value == date(2024, 3, 14) and d.ambiguous is False


@pytest.mark.parametrize(
    ("order", "expected"), [("DMY", date(2024, 4, 3)), ("MDY", date(2024, 3, 4))]
)
def test_d08_ambiguous_follows_order(order: str, expected: date) -> None:
    d = one("Date: 03/04/2024", order).event_date
    assert d.value == expected and d.ambiguous is True and d.raw == "03/04/2024"


def test_equal_parts_not_ambiguous() -> None:
    assert one("05/05/2024").event_date.ambiguous is False


def test_unambiguous_in_mdy() -> None:
    d = one("03/14/2024", "MDY").event_date
    assert d.value == date(2024, 3, 14) and d.ambiguous is False


@pytest.mark.parametrize("text", ["31/02/2024", "14/03/24", "14/13/2024", "03/14/2024", "0/0/2024"])
def test_impossible_or_short_years_skipped(text: str) -> None:
    assert find_dates(text, "DMY") == []


def test_qualifier_included_in_raw_and_approximate() -> None:
    text = "I processed it on or around 21 March 2024 on instructions"
    m = one(text)
    assert m.raw == "on or around 21 March 2024"
    assert m.event_date.approximate is True and m.event_date.value == date(2024, 3, 21)


@pytest.mark.parametrize("q", ["around", "about", "circa", "c.", "approximately"])
def test_other_qualifiers(q: str) -> None:
    m = one(f"It was {q} 5 June 2023")
    assert m.event_date.approximate and m.raw.lower().startswith(q)


def test_plain_date_is_not_approximate() -> None:
    assert one("on 21 March 2024").event_date.approximate is False


def test_no_dates_in_vague_text() -> None:
    assert find_dates("payable on the first day of each month", "DMY") == []
    assert find_dates("Marcus 2024 widgets", "DMY") == []  # "mar" inside a word is not March


def test_longest_overlap_wins_and_order() -> None:
    found = find_dates("March 14, 2024 and later March 2025", "DMY")
    assert [m.raw for m in found] == ["March 14, 2024", "March 2025"]


def test_multiple_dates_sorted() -> None:
    found = find_dates("From 1 April 2024 to 2 May 2024", "DMY")
    assert [m.event_date.value for m in found] == [date(2024, 4, 1), date(2024, 5, 2)]


@pytest.mark.parametrize(
    "phrase",
    ["last week", "next month", "yesterday", "this morning", "Today", "some days later",
     "a few weeks later", "earlier that day", "the following day", "two weeks later",
     "3 months ago"],
)  # fmt: skip
def test_relative_phrases(phrase: str) -> None:
    (m,) = find_relative(f"Then, {phrase}, we spoke.")
    assert m.raw == phrase


def test_d07_relative_only() -> None:
    text = "As discussed last week, funds received with thanks."
    assert find_dates(text, "DMY") == []
    (m,) = find_relative(text)
    assert text[m.start : m.end] == "last week"


def test_relative_not_inside_words() -> None:
    assert find_relative("the weekly report; todayish") == []
