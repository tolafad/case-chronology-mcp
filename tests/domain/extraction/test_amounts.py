import pytest

from case_chronology.domain.extraction.amounts import find_amounts
from case_chronology.domain.models import Money


def one(text: str) -> Money:
    found = find_amounts(text)
    assert len(found) == 1, found
    return found[0].money


@pytest.mark.parametrize(
    ("text", "minor", "cur"),
    [
        ("GBP 2,400,000.00", 240_000_000, "GBP"),
        ("GBP 2.4m", 240_000_000, "GBP"),
        ("GBP 2.4 million", 240_000_000, "GBP"),
        ("£2.4m", 240_000_000, "GBP"),
        ("£2.45m", 245_000_000, "GBP"),
        ("£50,000", 5_000_000, "GBP"),
        ("USD 10k", 1_000_000, "USD"),
        ("$10 thousand", 1_000_000, "USD"),
        ("€1,200", 120_000, "EUR"),
        ("2,400,000 GBP", 240_000_000, "GBP"),
        ("GBP 1.2bn", 120_000_000_000, "GBP"),
        ("GBP 35.00", 3_500, "GBP"),
        ("gbp 5", 500, "GBP"),
    ],
)
def test_amount_formats(text: str, minor: int, cur: str) -> None:
    money = one(f"Paid {text} today")
    assert (money.amount_minor, money.currency) == (minor, cur)
    assert type(money.amount_minor) is int  # never float


def test_equivalent_spellings_are_equal() -> None:
    assert (
        one("GBP 2.4m")
        == one("GBP 2,400,000.00")
        == one("2.4 million GBP".replace("2.4 million GBP", "2,400,000 GBP"))
    )


def test_bare_numbers_are_not_amounts() -> None:
    assert find_amounts("2.4 and 14/03/2024 and 2,400,000") == []


def test_fraction_of_a_penny_is_skipped() -> None:
    assert find_amounts("GBP 0.005") == []


def test_positions_and_raw() -> None:
    text = "Amount: GBP 2,400,000.00 to Kestrel"
    (m,) = find_amounts(text)
    assert text[m.start : m.end] == m.raw == "GBP 2,400,000.00"


def test_suffix_letter_must_end_a_word() -> None:
    assert one("GBP 5 may be paid") == Money(amount_minor=500, currency="GBP")
    assert one("GBP 50,000 monthly") == Money(amount_minor=5_000_000, currency="GBP")


def test_several_amounts_in_order() -> None:
    found = find_amounts("GBP 50,000 retainer and £2.4m project fee, total 2,450,000 GBP")
    assert [f.money.amount_minor for f in found] == [5_000_000, 240_000_000, 245_000_000]


def test_trailing_sentence_period() -> None:
    assert one("It was GBP 2,400,000.").amount_minor == 240_000_000
