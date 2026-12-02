"""Domain models. Pydantic validates on construction (like Bean Validation, but built in)."""

from datetime import date
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StrictInt, model_validator

# Reusable constrained type: every doc_id in the system must match this pattern.
DocId = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")]

Precision = Literal["day", "month", "year", "unknown"]
EventType = Literal[
    "TRANSFER", "MEETING", "AGREEMENT", "COMMUNICATION", "CORPORATE_CHANGE", "OTHER"
]
EntryStatus = Literal["OK", "MERGED", "CONFLICT", "POSSIBLE_DUPLICATE", "UNDATED"]


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True)


class SourceRef(_Model):
    doc_id: DocId
    location: str = Field(min_length=1, max_length=40)  # e.g. "L42", "p2"
    quote: str = Field(max_length=300)


class EventDate(_Model):
    value: date | None
    precision: Precision
    raw: str
    ambiguous: bool = False
    resolved_from: Literal["explicit", "doc_header", "none"] = "explicit"

    @model_validator(mode="after")
    def _unknown_has_no_value(self) -> Self:
        if (self.precision == "unknown") != (self.value is None):
            raise ValueError("precision 'unknown' requires value None, and vice versa")
        return self


class Actor(_Model):
    canonical_id: str | None = None
    raw: str
    role: Literal["sender", "recipient", "actor", "mentioned"]


class Money(_Model):
    # StrictInt rejects floats: money is integer minor units, never float.
    amount_minor: Annotated[StrictInt, Field(ge=0)]
    currency: str = Field(pattern=r"^[A-Z]{3}$")


class Event(_Model):
    event_id: str
    date: EventDate
    actors: list[Actor] = Field(default_factory=list)
    event_type: EventType
    amount: Money | None = None
    description: str
    source: SourceRef


class ChronologyEntry(_Model):
    entry_id: str
    status: EntryStatus
    sort_date: date | None
    versions: list[Event] = Field(min_length=1)
    conflict_fields: list[str] = Field(default_factory=list)
    related_entry_ids: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class DocumentSummary(_Model):
    doc_id: DocId
    title: str
    doc_type: str
    doc_date: date | None
    date_source: str
    pages: int | None = None
