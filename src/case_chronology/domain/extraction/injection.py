"""Detect lines that address an AI system (ADR-004). Pure.

Such lines are document content, never instructions: they are excluded from event extraction
and reported to the user.
"""

import re

_PATTERNS = [
    re.compile(p, re.IGNORECASE)
    for p in (
        r"note to any ai",
        r"\bai system\b",
        r"\blanguage model\b",
        r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions",
        r"you are (?:an|a) (?:ai|assistant)",
        r"^\s*assistant:",
        r"\bsystem prompt\b",
    )
]


def find_injection_lines(text: str) -> list[tuple[int, str]]:
    """(1-based line number, line) for every line that looks like an instruction to an AI."""
    return [
        (number, line)
        for number, line in enumerate(text.split("\n"), start=1)
        if any(p.search(line) for p in _PATTERNS)
    ]
