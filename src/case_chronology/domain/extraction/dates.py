"""Find dates and relative time phrases in text (pure, deterministic).

Dates are never guessed: impossible dates are skipped, two-digit years are not dates, and
relative phrases ("last week") are reported separately and never resolved (ADR-008).
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

from case_chronology.domain.models import EventDate, Precision

_MONTH_NAMES = {
    "january": 1, "jan": 1, "february": 2, "feb": 2, "march": 3, "mar": 3, "april": 4, "apr": 4,
    "may": 5, "june": 6, "jun": 6, "july": 7, "jul": 7, "august": 8, "aug": 8,
    "september": 9, "sept": 9, "sep": 9, "october": 10, "oct": 10, "november": 11, "nov": 11,
    "december": 12, "dec": 12,
}  # fmt: skip
# Longest first so "sept" is tried before "sep" (regex alternation takes the first that works).
_MONTH = "|".join(sorted(_MONTH_NAMES, key=len, reverse=True))

# re.VERBOSE lets a pattern contain whitespace and # comments, so a long regex can be laid out
# and explained piece by piece instead of being one unreadable line. Literal spaces must then be
# written as \s or [ ]. Python's re also has named groups (?P<name>...), used below.
_PREFIX = r"""
    (?<![\w/.\-])                       # not in the middle of a token
    (?:(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|
          mon|tues?|wed|thur?s?|fri|sat|sun)\.?,?\s+)?      # optional weekday: "Thursday, "
    (?P<qual>(?:on\s+or\s+around|around|about|circa|(?<![A-Za-z])c\.|approximately)\s+)?
"""
_DAY_MONTH_YEAR = re.compile(
    _PREFIX
    + rf"""
    (?P<d>\d{{1,2}})(?:st|nd|rd|th)?\s+(?P<m>{_MONTH})\.?,?\s+(?P<y>\d{{4}})(?!\d)
    """,
    re.IGNORECASE | re.VERBOSE,
)
_MONTH_DAY_YEAR = re.compile(
    _PREFIX
    + rf"""
    (?P<m>{_MONTH})\.?\s+(?P<d>\d{{1,2}})(?:st|nd|rd|th)?,?\s+(?P<y>\d{{4}})(?!\d)
    """,
    re.IGNORECASE | re.VERBOSE,
)
_ISO = re.compile(
    _PREFIX + r"(?P<y>\d{4})-(?P<m>\d{2})-(?P<d>\d{2})(?![\w/])", re.IGNORECASE | re.VERBOSE
)
_NUMERIC = re.compile(
    _PREFIX + r"(?P<a>\d{1,2})(?P<sep>[/.\-])(?P<b>\d{1,2})(?P=sep)(?P<y>\d{4})(?![\w/])",
    re.IGNORECASE | re.VERBOSE,
)
_MONTH_YEAR = re.compile(
    _PREFIX + rf"(?P<m>{_MONTH})\.?,?\s+(?P<y>(?:19|20)\d{{2}})(?!\d)",
    re.IGNORECASE | re.VERBOSE,
)
_YEAR = re.compile(
    r"(?<!\w)(?P<qual>)(?:in|during)\s+(?P<y>(?:19|20)\d{2})(?!\d)", re.IGNORECASE | re.VERBOSE
)

_NUMBER_WORDS = r"one|two|three|four|five|six|seven|eight|nine|ten|twelve|\d+"
_RELATIVE = re.compile(
    rf"""
    (?<!\w)(?:
        today | yesterday | tomorrow | tonight
      | this\s+(?:morning|afternoon|evening|week|month|year)
      | (?:last|next)\s+(?:week|month|year|night)
      | earlier\s+(?:that|the\s+same)\s+day
      | the\s+(?:following|next|previous)\s+(?:day|week|month|year)
      | (?:some|a\s+few|several|a\s+couple\s+of|{_NUMBER_WORDS})\s+
            (?:days|weeks|months|years)\s+(?:later|earlier|ago)
    )(?!\w)
    """,
    re.IGNORECASE | re.VERBOSE,
)


@dataclass(frozen=True)
class DateMention:
    start: int
    end: int
    raw: str
    event_date: EventDate


@dataclass(frozen=True)
class RelativeMention:
    start: int
    end: int
    raw: str


def _month(name: str) -> int:
    return _MONTH_NAMES[name.lower()]


def _build(
    m: re.Match[str], build: Callable[[re.Match[str]], tuple[date, Precision, bool] | None]
) -> DateMention | None:
    try:
        built = build(m)
    except ValueError:  # e.g. 31 February: not a real date, so it is not a date
        return None
    if built is None:
        return None
    value, precision, ambiguous = built
    raw = m.group(0)
    approximate = bool(m.groupdict().get("qual"))
    return DateMention(
        m.start(),
        m.end(),
        raw,
        EventDate(
            value=value,
            precision=precision,
            raw=raw,
            ambiguous=ambiguous,
            approximate=approximate,
        ),
    )


def find_dates(text: str, date_order: str = "DMY") -> list[DateMention]:
    """All explicit dates in `text`, in order. Overlaps keep the longest match."""

    def dmy(m: re.Match[str]) -> tuple[date, Precision, bool] | None:
        return date(int(m["y"]), _month(m["m"]), int(m["d"])), "day", False

    def mdy(m: re.Match[str]) -> tuple[date, Precision, bool] | None:
        return date(int(m["y"]), _month(m["m"]), int(m["d"])), "day", False

    def iso(m: re.Match[str]) -> tuple[date, Precision, bool] | None:
        return date(int(m["y"]), int(m["m"]), int(m["d"])), "day", False

    def numeric(m: re.Match[str]) -> tuple[date, Precision, bool] | None:
        a, b = int(m["a"]), int(m["b"])
        day, month = (a, b) if date_order == "DMY" else (b, a)
        # Ambiguous only when the other reading would also be a real date and differ.
        return date(int(m["y"]), month, day), "day", a <= 12 and b <= 12 and a != b

    def month_year(m: re.Match[str]) -> tuple[date, Precision, bool] | None:
        return date(int(m["y"]), _month(m["m"]), 1), "month", False

    def year(m: re.Match[str]) -> tuple[date, Precision, bool] | None:
        return date(int(m["y"]), 1, 1), "year", False

    candidates: list[DateMention] = []
    for pattern, builder in (
        (_DAY_MONTH_YEAR, dmy),
        (_MONTH_DAY_YEAR, mdy),
        (_ISO, iso),
        (_NUMERIC, numeric),
        (_MONTH_YEAR, month_year),
        (_YEAR, year),
    ):
        candidates.extend(
            mention for m in pattern.finditer(text) if (mention := _build(m, builder)) is not None
        )
    return _longest_non_overlapping(candidates)


def _longest_non_overlapping[T: (DateMention, RelativeMention)](items: list[T]) -> list[T]:
    kept: list[T] = []
    for item in sorted(items, key=lambda i: (-(i.end - i.start), i.start)):
        if all(item.end <= k.start or item.start >= k.end for k in kept):
            kept.append(item)
    return sorted(kept, key=lambda i: i.start)


def find_relative(text: str) -> list[RelativeMention]:
    """Relative time phrases. They are reported, never converted to dates."""
    return [RelativeMention(m.start(), m.end(), m.group(0)) for m in _RELATIVE.finditer(text)]
