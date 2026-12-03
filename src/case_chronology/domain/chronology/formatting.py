"""Small date helpers shared by the builder and the renderers (pure)."""

from datetime import date

from case_chronology.domain.models import EventDate

_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def fmt_date(value: date, precision: str = "day") -> str:
    """'14 Mar 2024', 'Mar 2024' or '2024' (no locale: output must not depend on the machine)."""
    if precision == "year":
        return str(value.year)
    if precision == "month":
        return f"{_MONTHS[value.month - 1]} {value.year}"
    return f"{value.day} {_MONTHS[value.month - 1]} {value.year}"


def fmt_event_date(d: EventDate) -> str:
    """Display form without flags; undated shows an em dash."""
    return "—" if d.value is None else fmt_date(d.value, d.precision)


def alternate_reading(d: EventDate) -> date | None:
    """The other reading of an ambiguous numeric date (day and month swapped)."""
    if d.value is None or not d.ambiguous:
        return None
    try:
        return date(d.value.year, d.value.day, d.value.month)
    except ValueError:
        return None
