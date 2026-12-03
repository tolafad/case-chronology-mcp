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


def date_label(d: EventDate) -> str:
    """Display form with flags: ≈ for approximate, ⚠ for an ambiguous numeric date."""
    label = fmt_event_date(d)
    if d.approximate:
        label = f"≈ {label}"
    if d.ambiguous:
        label += " ⚠"
    return label


def short_ids(doc_ids: set[str]) -> dict[str, str]:
    """'D05_bank_note' -> 'D05' when that prefix is unique, else the full id."""
    prefixes = [d.split("_")[0] for d in doc_ids]
    return {d: (d.split("_")[0] if prefixes.count(d.split("_")[0]) == 1 else d) for d in doc_ids}


def unique(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))
