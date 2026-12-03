"""Find money amounts. Decimal only, never float; stored as integer minor units."""

import re
from dataclasses import dataclass
from decimal import Decimal

from case_chronology.domain.models import Money

_SYMBOLS = {"£": "GBP", "$": "USD", "€": "EUR"}
_MULTIPLIERS = {
    "k": Decimal(10**3), "thousand": Decimal(10**3),
    "m": Decimal(10**6), "million": Decimal(10**6),
    "bn": Decimal(10**9), "billion": Decimal(10**9),
}  # fmt: skip
_NUMBER = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
_SUFFIX = r"(?:billion|million|thousand|bn|k|m)(?![A-Za-z])"
_CODE = r"(?:GBP|USD|EUR)"

# Currency first ("GBP 2.4m", "£50,000") ...
_PREFIXED = re.compile(
    rf"""
    (?<![A-Za-z\d])(?P<cur>{_CODE}|[£$€])\s?(?P<num>{_NUMBER})(?:\s?(?P<suf>{_SUFFIX}))?(?![\d])
    """,
    re.IGNORECASE | re.VERBOSE,
)
# ... or currency last ("2,400,000 GBP").
_SUFFIXED = re.compile(
    rf"""
    (?<![\d,.])(?P<num>{_NUMBER})(?:\s?(?P<suf>{_SUFFIX}))?\s(?P<cur>{_CODE})(?![A-Za-z])
    """,
    re.IGNORECASE | re.VERBOSE,
)


@dataclass(frozen=True)
class AmountMention:
    start: int
    end: int
    raw: str
    money: Money


def _money(m: re.Match[str]) -> Money | None:
    cur = m["cur"].upper()
    cur = _SYMBOLS.get(cur, cur)
    value = Decimal(m["num"].replace(",", ""))
    if m["suf"]:
        value *= _MULTIPLIERS[m["suf"].lower()]
    minor = value * 100
    if minor != minor.to_integral_value():  # a fraction of a penny is not an amount we trust
        return None
    return Money(amount_minor=int(minor), currency=cur)


def find_amounts(text: str) -> list[AmountMention]:
    """All currency amounts in `text`, in order. A bare number ("2.4") is never an amount."""
    found: list[AmountMention] = []
    for pattern in (_PREFIXED, _SUFFIXED):
        for m in pattern.finditer(text):
            money = _money(m)
            overlaps = any(m.start() < f.end and f.start < m.end() for f in found)
            if money is not None and not overlaps:  # prefixed form wins over suffixed
                found.append(AmountMention(m.start(), m.end(), m.group(0), money))
    return sorted(found, key=lambda f: f.start)
