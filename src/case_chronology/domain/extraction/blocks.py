"""Split document text into record blocks, paragraphs and headings (ADR-008). Pure.

Everything keeps its 1-based line number so citations can say "L42".
"""

import re
from dataclasses import dataclass
from typing import Literal

# A "Label: value" line. The label is short and made of letters, spaces and a few symbols.
_RECORD_LINE = re.compile(r"^\s*[A-Za-z][A-Za-z /()&-]{0,40}:\s+\S")
_HEADING = re.compile(r"^\s{0,3}#{1,6}\s")
_EMPHASIS = re.compile(r"\*\*|__")

BlockKind = Literal["record", "paragraph", "heading"]


@dataclass(frozen=True)
class Block:
    kind: BlockKind
    start_line: int  # 1-based, inclusive
    end_line: int  # 1-based, inclusive
    lines: tuple[str, ...]


def normalise(text: str) -> str:
    """Remove markdown emphasis and trailing spaces. Never adds or removes lines."""
    return "\n".join(_EMPHASIS.sub("", line).rstrip() for line in text.split("\n"))


def _flush(run: list[tuple[int, str]], blocks: list[Block]) -> None:
    """Turn one run of non-blank, non-heading lines into record and paragraph blocks."""
    segments: list[tuple[bool, list[tuple[int, str]]]] = []  # (is_label_line, lines)
    for item in run:
        is_label = bool(_RECORD_LINE.match(item[1]))
        if segments and segments[-1][0] == is_label:
            segments[-1][1].append(item)
        else:
            segments.append((is_label, [item]))
    # A single label-like line is just prose; only a run of two or more is a record.
    merged: list[tuple[bool, list[tuple[int, str]]]] = []
    for is_label, items in segments:
        kind = is_label and len(items) >= 2
        if merged and merged[-1][0] == kind and not kind:
            merged[-1][1].extend(items)
        else:
            merged.append((kind, list(items)))
    for is_record, items in merged:
        blocks.append(
            Block(
                "record" if is_record else "paragraph",
                items[0][0],
                items[-1][0],
                tuple(line for _, line in items),
            )
        )


def split_blocks(text: str) -> list[Block]:
    """Split (normalised) text into blocks in document order."""
    blocks: list[Block] = []
    run: list[tuple[int, str]] = []
    for number, line in enumerate(text.split("\n"), start=1):
        if not line.strip():
            _flush(run, blocks)
            run = []
        elif _HEADING.match(line):
            _flush(run, blocks)
            run = []
            blocks.append(Block("heading", number, number, (line,)))
        else:
            run.append((number, line))
    _flush(run, blocks)
    return blocks


def record_fields(block: Block) -> list[tuple[str, str, int]]:
    """(label, value, line_number) for each line of a record block."""
    fields: list[tuple[str, str, int]] = []
    for offset, line in enumerate(block.lines):
        label, _, value = line.partition(":")
        fields.append((label.strip(), value.strip(), block.start_line + offset))
    return fields


def is_email(blocks: list[Block]) -> bool:
    """True when the document opens with From: and (To: or Subject:) lines.

    A document that opens with a markdown heading is a memo, not an email, even when it has
    From:/To: lines.
    """
    if not blocks or blocks[0].kind != "record":
        return False
    labels = {label.casefold() for label, _, _ in record_fields(blocks[0])}
    return "from" in labels and bool(labels & {"to", "subject"})


# Words ending in a full stop that do not end a sentence.
_ABBREVIATIONS = {
    "mr.", "mrs.", "ms.", "dr.", "miss.", "ltd.", "plc.", "co.", "c.", "inc.", "approx.",
    "no.", "vs.", "p.m.", "a.m.", "st.", "e.g.", "i.e.", "etc.",
}  # fmt: skip
_BOUNDARY = re.compile(
    r"""(?<=[.!?])["'”’)\]]*\s+(?=["“'(\[]*[A-Z0-9])   # full stop, then a capital or digit
      | \n(?=\s*(?:[-*•]|\d+[.)])\s)                    # a new list item also starts a sentence
    """,
    re.VERBOSE,
)
_INITIAL_OR_LIST_NUMBER = re.compile(r"(?:[a-z]|\d{1,3})\.")


def split_sentences(paragraph: str) -> list[tuple[int, int]]:
    """(start, end) offsets of each sentence. Does not split after Mr., Ltd., initials or "1."."""
    cuts = [0]
    for m in _BOUNDARY.finditer(paragraph):
        if m.group(0).startswith("\n"):
            cuts.append(m.end())
            continue
        words = paragraph[: m.start()].rsplit(None, 1)
        last = words[-1].lower() if words else ""
        if last in _ABBREVIATIONS or _INITIAL_OR_LIST_NUMBER.fullmatch(last):
            continue
        cuts.append(m.end())
    cuts.append(len(paragraph))
    spans = []
    for start, end in zip(cuts, cuts[1:], strict=False):
        piece = paragraph[start:end]
        lead = len(piece) - len(piece.lstrip())
        if piece.strip():
            spans.append((start + lead, start + len(piece.rstrip())))
    return spans
