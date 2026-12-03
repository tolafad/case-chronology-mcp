"""Builders for small synthetic events used by matcher and builder tests."""

from datetime import date

from case_chronology.domain.models import (
    Actor,
    ActorRole,
    Event,
    EventDate,
    EventType,
    Money,
    SourceRef,
)


def ev(
    doc: str,
    etype: EventType = "TRANSFER",
    when: date | None = date(2024, 3, 14),
    *,
    precision: str = "day",
    amount: int | None = 100,
    people: tuple[tuple[str, ActorRole], ...] = (("a", "actor"),),
    description: str = "Payment",
    quote: str = "a quote",
    location: str = "L1",
    ambiguous: bool = False,
) -> Event:
    return Event(
        event_id=f"{doc}-{location}-{when}",
        date=EventDate(
            value=when,
            precision=precision if when else "unknown",  # type: ignore[arg-type]
            raw=str(when or ""),
            ambiguous=ambiguous,
        ),
        actors=[Actor(canonical_id=c, raw=c, role=r) for c, r in people],
        event_type=etype,
        amount=Money(amount_minor=amount, currency="GBP") if amount is not None else None,
        description=description,
        source=SourceRef(doc_id=doc, location=location, quote=quote),
    )
