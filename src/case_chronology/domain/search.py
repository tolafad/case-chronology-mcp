"""Literal, case-insensitive line search across documents (pure)."""

from collections.abc import Iterable
from dataclasses import dataclass

from case_chronology.domain.errors import CaseError
from case_chronology.domain.models import LoadedDocument

SNIPPET_CHARS = 160


@dataclass(frozen=True)
class SearchHit:
    doc_id: str
    snippet: str
    line: str  # "L4" for txt/md, "p1 L4" for PDFs
    order: tuple[int, int]  # (page, line) for stable sorting


@dataclass(frozen=True)
class SearchOutcome:
    results: list[SearchHit]
    total_matches: int
    truncated: bool


def _snippet(line: str, term: str) -> str:
    line = line.strip()
    if len(line) <= SNIPPET_CHARS:
        return line
    pos = max(line.lower().find(term), 0)
    start = max(0, min(pos - (SNIPPET_CHARS - len(term)) // 2, len(line) - SNIPPET_CHARS))
    end = start + SNIPPET_CHARS
    return ("…" if start > 0 else "") + line[start:end] + ("…" if end < len(line) else "")


def search(docs: Iterable[LoadedDocument], query: str, max_results: int) -> SearchOutcome:
    """A line matches when every whitespace-separated term occurs in it. Terms are literal."""
    terms = query.lower().split()
    if not terms:
        raise CaseError("INVALID_INPUT", "query must contain at least one search term")
    hits: list[SearchHit] = []
    for doc in sorted(docs, key=lambda d: d.doc_id):
        for page_no, page in enumerate(doc.pages, start=1):
            for line_no, line in enumerate(page.split("\n"), start=1):
                lowered = line.lower()
                if all(t in lowered for t in terms):
                    label = f"p{page_no} L{line_no}" if doc.file_type == "pdf" else f"L{line_no}"
                    hits.append(
                        SearchHit(doc.doc_id, _snippet(line, terms[0]), label, (page_no, line_no))
                    )
    hits.sort(key=lambda h: (h.doc_id, h.order))
    return SearchOutcome(hits[:max_results], len(hits), len(hits) > max_results)
