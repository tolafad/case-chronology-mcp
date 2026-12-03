"""Pagination of long document text (pure)."""

from case_chronology.domain.errors import CaseError

_BREAK_ZONE = 0.2  # prefer a newline break inside the last 20% of a page


def join_pages(pages: list[str]) -> str:
    """Join PDF pages with visible markers so a reader can cite 'p2'."""
    return "\n\n".join(f"[Page {i}]\n\n{p}" for i, p in enumerate(pages, start=1))


def _boundaries(text: str, page_chars: int) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    start = 0
    while start < len(text):
        end = min(start + page_chars, len(text))
        if end < len(text):
            window = start + int(page_chars * (1 - _BREAK_ZONE))
            cut = text.rfind("\n", window, end)
            if cut != -1:
                end = cut + 1  # keep the newline on this page
        spans.append((start, end))
        start = end
    return spans or [(0, 0)]


def paginate(text: str, page: int, page_chars: int) -> tuple[str, int]:
    """Return (text of `page`, total_pages). Pages are 1-based; out of range is INVALID_INPUT."""
    spans = _boundaries(text, page_chars)
    if not 1 <= page <= len(spans):
        raise CaseError("INVALID_INPUT", f"page must be between 1 and {len(spans)}")
    start, end = spans[page - 1]
    return text[start:end], len(spans)
