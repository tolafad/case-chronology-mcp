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
    approximate: bool = False  # "on or around ...": the source itself is not exact
    resolved_from: Literal["explicit", "doc_header", "none"] = "explicit"

    @model_validator(mode="after")
    def _unknown_has_no_value(self) -> Self:
        if (self.precision == "unknown") != (self.value is None):
            raise ValueError("precision 'unknown' requires value None, and vice versa")
        return self


ActorRole = Literal["sender", "recipient", "actor", "mentioned"]


class Actor(_Model):
    canonical_id: str | None = None
    raw: str
    role: ActorRole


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


class LoadedDocument(_Model):
    """A document's text, already decoded. PDFs have one string per page."""

    doc_id: DocId
    file_type: Literal["txt", "md", "pdf"]
    pages: list[str]  # txt/md = a single page
    size_bytes: int = Field(ge=0)


class CastMember(_Model):
    canonical_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    kind: Literal["person", "organisation"]
    role: str | None = None
    aliases: list[str] = Field(default_factory=list)


class Cast(_Model):
    """The known people and organisations. canonical_ids and aliases must be unambiguous."""

    members: list[CastMember] = Field(default_factory=list)

    @model_validator(mode="after")
    def _unambiguous(self) -> Self:
        ids = [m.canonical_id for m in self.members]
        dup_ids = sorted({i for i in ids if ids.count(i) > 1})
        if dup_ids:
            raise ValueError(f"duplicate canonical_id: {', '.join(dup_ids)}")
        owner: dict[str, str] = {}
        for m in self.members:
            for alias in m.aliases:
                key = alias.casefold()
                if owner.setdefault(key, m.canonical_id) != m.canonical_id:
                    raise ValueError(f"alias {alias!r} belongs to more than one member")
        return self


class UndatedMention(_Model):
    """A relative time phrase ("last week") we deliberately did not turn into a date."""

    raw: str
    source: SourceRef


class ExtractionWarning(_Model):
    kind: Literal["possible_prompt_injection"]
    location: str
    quote: str = Field(max_length=300)
    note: str


class ExtractionResult(_Model):
    events: list[Event] = Field(default_factory=list)
    undated_mentions: list[UndatedMention] = Field(default_factory=list)
    warnings: list[ExtractionWarning] = Field(default_factory=list)


class FlaggedItem(_Model):
    """Text that looks like an instruction to an AI system, reported rather than followed."""

    doc_id: DocId
    location: str
    quote: str = Field(max_length=300)
    note: str


class PersonEntry(_Model):
    """One chronology entry seen from one person's point of view."""

    entry: ChronologyEntry
    roles: list[ActorRole] = Field(min_length=1)  # across every version, strongest first
    role: ActorRole  # summary role: sender > actor > recipient > mentioned
    knew: bool  # recipient/sender of a communication, or present at a meeting
    acted: bool  # sender or actor


class PersonTimeline(_Model):
    person: CastMember
    entries: list[PersonEntry]
    counts: dict[str, int] = Field(default_factory=dict)


class Chronology(_Model):
    entries: list[ChronologyEntry]
    flagged: list[FlaggedItem] = Field(default_factory=list)
    undated_mentions: list[UndatedMention] = Field(default_factory=list)
    stats: dict[str, int] = Field(default_factory=dict)
