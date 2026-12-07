"""Request and response models. The responses mirror the MCP tool outputs.

Defined here rather than imported from case_chronology: the workbench knows the server only
through MCP (ADR-012).
"""

from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    q: Annotated[str, Field(min_length=1, max_length=200)]


class PersonRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Annotated[str, Field(min_length=1, max_length=100)]


class Health(BaseModel):
    status: str
    tools: list[str]


class DocumentSummary(BaseModel):
    doc_id: str
    title: str
    doc_type: str
    doc_date: str | None
    date_source: str | None
    pages: int | None


class DocumentList(BaseModel):
    documents: list[DocumentSummary]


class DocumentPage(BaseModel):
    doc_id: str
    page: int
    total_pages: int
    text: str


class SearchHit(BaseModel):
    doc_id: str
    snippet: str
    line: str


class SearchResults(BaseModel):
    results: list[SearchHit]
    total_matches: int
    truncated: bool


class Events(BaseModel):
    doc_id: str
    events: list[dict[str, Any]]
    undated_mentions: list[Any]
    warnings: list[Any]


class Chronology(BaseModel):
    stats: dict[str, Any]
    markdown: str
    csv: str


class PersonTimeline(BaseModel):
    person: dict[str, Any]
    entries: list[dict[str, Any]]
    counts: dict[str, int]
    markdown: str


class Source(BaseModel):
    doc_id: str
    location: str
    quote: str


class Version(BaseModel):
    date: str | None
    date_raw: str
    precision: str
    approximate: bool
    ambiguous: bool
    event_type: str
    description: str
    people: list[str]
    amount_minor: int | None
    currency: str | None
    source: Source


class Entry(BaseModel):
    entry_id: str
    status: str
    conflict_fields: list[str]
    related_entry_ids: list[str]
    notes: str
    versions: list[Version]


class ChronologyRows(BaseModel):
    stats: dict[str, Any]
    entries: list[Entry]
    undated_text: str
    flagged_text: str
    source_key: str
