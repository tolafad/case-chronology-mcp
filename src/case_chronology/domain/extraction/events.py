"""Deterministic event extraction (ADR-008). No LLM, no I/O.

Documents are split into record blocks ("Label: value" lines) and prose paragraphs. A record
line's *label* sets the event type; in prose, a keyword lexicon does. Only explicit dates make
dated events: relative phrases are reported, never resolved. Anything we cannot date stays
undated rather than being guessed.
"""

import hashlib
import re
from dataclasses import dataclass, replace

from case_chronology.domain.extraction.actors import find_actors, parse_address_list
from case_chronology.domain.extraction.amounts import find_amounts
from case_chronology.domain.extraction.blocks import (
    Block,
    is_email,
    normalise,
    record_fields,
    split_blocks,
    split_sentences,
)
from case_chronology.domain.extraction.dates import find_dates, find_relative
from case_chronology.domain.extraction.injection import find_injection_lines
from case_chronology.domain.models import (
    Actor,
    ActorRole,
    Cast,
    Event,
    EventDate,
    EventType,
    ExtractionResult,
    ExtractionWarning,
    LoadedDocument,
    Money,
    SourceRef,
    UndatedMention,
)

# Keyword lexicon for prose. Order IS the priority: the first type with a match wins.
LEXICON: dict[EventType, tuple[str, ...]] = {
    "CORPORATE_CHANGE": (
        r"resign\w*", r"ceased to hold office", r"appointed", r"termination of appointment",
    ),
    "MEETING": (r"meeting", r"minutes"),
    "TRANSFER": (r"transfer\w*", r"payment", r"paid", r"wire", r"remitted"),
    "AGREEMENT": (r"signed", r"agreement", r"contract"),
    "COMMUNICATION": (
        r"emails?", r"emailed", r"wrote", r"letter", r"memorandum", r"called", r"told",
    ),
}  # fmt: skip
_LEXICON_RE = {
    etype: re.compile(r"(?<!\w)(?:" + "|".join(words) + r")(?!\w)", re.IGNORECASE)
    for etype, words in LEXICON.items()
}
# Record-line labels that give the event type directly.
_LABEL_TYPES: dict[str, EventType] = {
    "date of meeting": "MEETING",
    "execution date": "TRANSFER",
    "payment date": "TRANSFER",
    "value date": "TRANSFER",
    "received": "COMMUNICATION",
    "filed": "COMMUNICATION",
}
_PAYER_LABELS = ("account holder", "debit account", "from account", "payer")
_PAYEE_LABELS = ("beneficiary", "payee", "to account")
_QUOTE_MAX = 300
# "I" in a witness statement means the declarant, named on a "Witness:" line. Case-sensitive on
# purpose: lower-case "i" is not a pronoun.
_FIRST_PERSON = re.compile(r"(?<![\w'])I(?![\w'])")
_WITNESS_LINE = re.compile(r"^Witness:[ 	]*(.+)$", re.MULTILINE)
# What a communication was, from its own words (never guessed): first keyword in the sentence.
_MEDIA = re.compile(r"(?<!\w)(email|letter|memorandum|call)\w*", re.IGNORECASE)
_MEDIUM_NAMES = {"email": "Email", "letter": "Letter", "memorandum": "Memorandum", "call": "Call"}
_INJECTION_NOTE = "Treated as document content, not followed."


@dataclass(frozen=True)
class _Ctx:
    doc_id: str
    cast: Cast
    names: dict[str, str]
    date_order: str
    threshold: int
    prefix: str  # "" for text files, "p2 " for PDF page 2
    email: bool
    heading: str
    email_actors: tuple[Actor, ...] = ()
    declarant: Actor | None = None  # the witness, when the document names one in the cast


def format_money(money: Money) -> str:
    """'GBP 2,400,000.00' from integer minor units (no floats)."""
    major, minor = divmod(money.amount_minor, 100)
    return f"{money.currency} {major:,}.{minor:02d}"


def _collapse(text: str) -> str:
    return " ".join(text.split())


def verify_quote(doc_text: str, quote: str) -> bool:
    """True when `quote` is verbatim in the document (whitespace-collapsed, emphasis removed).

    A leading or trailing "…" marks a clipped quote and is ignored.
    """
    needle = _collapse(quote.strip().strip("…"))
    return bool(needle) and needle in _collapse(normalise(doc_text))


def _clip(text: str, anchor: str = "") -> str:
    """Collapse whitespace and cap at 300 chars on a word boundary, keeping `anchor` in view."""
    text = _collapse(text)
    if len(text) <= _QUOTE_MAX:
        return text
    at = max(text.find(anchor), 0) if anchor else 0
    start = 0
    if at + len(anchor) > _QUOTE_MAX - 20:
        start = max(text.rfind(" ", 0, max(at - 100, 0)) + 1, 0)
    body = text[start : start + _QUOTE_MAX - 2]
    body = body[: body.rfind(" ")] if " " in body[1:] else body
    return ("…" if start else "") + body + "…"


def _event_id(doc_id: str, location: str, raw: str) -> str:
    key = f"{doc_id}|{location}|{raw}".encode()
    return hashlib.sha1(key, usedforsecurity=False).hexdigest()[:16]  # an id, not security


def _dedupe_actors(actors: list[Actor]) -> list[Actor]:
    seen: set[str] = set()
    out: list[Actor] = []
    for actor in actors:
        key = actor.canonical_id or f"raw:{actor.raw.casefold()}"
        if key not in seen:
            seen.add(key)
            out.append(actor)
    return out


def _actors(text: str, role: ActorRole, ctx: _Ctx) -> list[Actor]:
    return [
        Actor(canonical_id=a.canonical_id, raw=_collapse(a.raw), role=role)
        for a in find_actors(text, ctx.cast, ctx.threshold)
    ]


def _header_actors(value: str, role: ActorRole, ctx: _Ctx) -> list[Actor]:
    """From/To/Cc values. Real emails keep display names even when they are not in the cast."""
    if not ctx.email:
        return _actors(value, role, ctx)
    out: list[Actor] = []
    for display in parse_address_list(value):
        found = _actors(display, role, ctx)
        out.extend(found or [Actor(canonical_id=None, raw=display, role=role)])
    return out


def _name(actor: Actor, ctx: _Ctx) -> str:
    return ctx.names.get(actor.canonical_id or "", actor.raw)


def _build_event(
    ctx: _Ctx,
    location: str,
    date: EventDate,
    etype: EventType,
    actors: list[Actor],
    amount: Money | None,
    description: str,
    quote: str,
) -> Event:
    return Event(
        event_id=_event_id(ctx.doc_id, location, date.raw),
        date=date,
        actors=_dedupe_actors(actors),
        event_type=etype,
        amount=amount,
        description=description,
        source=SourceRef(doc_id=ctx.doc_id, location=location, quote=quote),
    )


def _record_type(label: str, header: bool) -> EventType | None:
    if label in _LABEL_TYPES:
        return _LABEL_TYPES[label]
    if label == "date":
        return "COMMUNICATION" if header else "OTHER"
    return "OTHER" if "date" in label else None


def _record_events(block: Block, ctx: _Ctx, first_block: bool, order: str) -> list[Event]:
    fields = record_fields(block)
    by_label = {label.casefold(): value for label, value, _ in fields}
    header = "from" in by_label
    actors: list[Actor] = []
    for label, value, _ in fields:
        lab = label.casefold()
        if lab in ("from", "to", "cc"):
            actors += _header_actors(value, "sender" if lab == "from" else "recipient", ctx)
        else:
            actors += _actors(value, "mentioned" if header else "actor", ctx)
    amount = None
    if "amount" in by_label and (found := find_amounts(by_label["amount"])):
        amount = found[0].money

    def side(labels: tuple[str, ...]) -> str | None:
        for lab in labels:
            if lab in by_label and (hit := find_actors(by_label[lab], ctx.cast, ctx.threshold)):
                return ctx.names.get(hit[0].canonical_id or "", _collapse(hit[0].raw))
        return None

    def communication_text(label: str, value: str) -> str:
        if header:
            senders = [_name(a, ctx) for a in actors if a.role == "sender"]
            recipients = [_name(a, ctx) for a in actors if a.role == "recipient"]
            kind = "Email" if ctx.email else "Memo"
            text = f"{kind} from {', '.join(senders) or 'unknown sender'}"
            if recipients:
                text += f" to {', '.join(recipients)}"
            return f"{text}: {by_label['subject']}" if "subject" in by_label else text
        if "filing type" in by_label:
            return f"Filing received: {by_label['filing type']}"
        return f"{label}: {value}"

    events: list[Event] = []
    saw_date_line = False
    for label, value, line_no in fields:
        lab = label.casefold()
        etype = _record_type(lab, header)
        if etype is None:
            continue
        mentions = find_dates(value, order)
        if mentions:
            date = mentions[0].event_date
        elif header and lab == "date":  # a Date line we cannot read: undated, not dropped
            date = EventDate(value=None, precision="unknown", raw=value, resolved_from="none")
        else:
            continue
        saw_date_line = saw_date_line or lab == "date"
        if etype == "TRANSFER":
            payer, payee = side(_PAYER_LABELS), side(_PAYEE_LABELS)
            text = f"Payment of {format_money(amount)}" if amount else "Payment"
            if payer and payee:
                text += f" from {payer} to {payee}"
        elif etype == "MEETING":
            text = "Board meeting" if "board" in ctx.heading.casefold() else "Meeting"
        elif etype == "COMMUNICATION":
            text = communication_text(label, value)
        else:
            text = f"{label}: {value}"
        quote = _clip(block.lines[line_no - block.start_line])
        events.append(
            _build_event(ctx, f"{ctx.prefix}L{line_no}", date, etype, actors, amount, text, quote)
        )
    if ctx.email and first_block and not saw_date_line:
        # An email with no Date header is still evidence: list it as undated.
        events.append(
            _build_event(
                ctx,
                f"{ctx.prefix}L{block.start_line}",
                EventDate(value=None, precision="unknown", raw="", resolved_from="none"),
                "COMMUNICATION",
                actors,
                None,
                communication_text("", ""),
                _clip(block.lines[0]),
            )
        )
    return events


def classify_sentence(sentence: str) -> tuple[EventType, int | None]:
    """Event type by lexicon priority, and where its first keyword sits in the sentence."""
    for etype, pattern in _LEXICON_RE.items():
        if hit := pattern.search(sentence):
            return etype, hit.start()
    return "OTHER", None


def find_declarant(text: str, cast: Cast, threshold: int) -> Actor | None:
    """The person on a `Witness:` line, only if the cast knows them (never an invented name)."""
    match = _WITNESS_LINE.search(text)
    if match is None:
        return None
    for hit in find_actors(match.group(1), cast, threshold):
        if hit.canonical_id is not None:
            return Actor(canonical_id=hit.canonical_id, raw=_collapse(hit.raw), role="actor")
    return None


def _prose_description(etype: EventType, sentence: str, amount: Money | None) -> str:
    low = sentence.casefold()
    if etype == "TRANSFER":
        return f"Payment of {format_money(amount)}" if amount else "Payment"
    if etype == "MEETING":
        return "Board meeting" if "board" in low else "Meeting"
    if etype == "AGREEMENT":
        return "Agreement signed" if "signed" in low else "Agreement"
    if etype == "CORPORATE_CHANGE":
        return "Resignation" if "resign" in low else "Corporate change"
    if etype == "COMMUNICATION":
        medium = _MEDIA.search(sentence)
        return _MEDIUM_NAMES[medium.group(1).casefold()] if medium else "Communication"
    return "Dated item"


def _describe(
    etype: EventType,
    sentence: str,
    amount: Money | None,
    ctx: _Ctx,
    first_person: bool,
    actors: list[Actor],
) -> str:
    """Prose description; a communication by the declarant says who made it."""
    text = _prose_description(etype, sentence, amount)
    if etype == "COMMUNICATION" and first_person and ctx.declarant is not None:
        by = next((a for a in actors if a.canonical_id == ctx.declarant.canonical_id), None)
        if by is not None and by.role == "actor":
            return f"{text} by {ctx.names.get(by.canonical_id or '', by.raw)}"
    return text


def _paragraph(block: Block, ctx: _Ctx, order: str) -> tuple[list[Event], list[UndatedMention]]:
    para = "\n".join(block.lines)
    dates = find_dates(para, order)
    relative = find_relative(para)
    if not dates and not relative:
        return [], []
    sentences = split_sentences(para)
    people = find_actors(para, ctx.cast, ctx.threshold)
    amounts = find_amounts(para)

    def sentence_of(pos: int) -> tuple[int, int]:
        return next(((s, e) for s, e in sentences if s <= pos < e), (0, len(para)))

    def line_of(pos: int) -> int:
        return block.start_line + para.count("\n", 0, pos)

    events: list[Event] = []
    for mention in dates:
        s, e = sentence_of(mention.start)
        sentence = para[s:e]
        etype, keyword_at = classify_sentence(sentence)
        actors = [
            Actor(
                canonical_id=a.canonical_id,
                raw=_collapse(a.raw),
                # Heuristic: someone named before the event keyword is likely doing it.
                role="actor"
                if keyword_at is not None and s <= a.start < s + keyword_at
                else "mentioned",
            )
            for a in people
        ]
        actors += list(ctx.email_actors)
        first_person = _FIRST_PERSON.search(sentence)
        if ctx.declarant is not None and first_person is not None:
            # "I sent him an email": the declarant is the actor if "I" comes before the keyword.
            doing = keyword_at is not None and first_person.start() < keyword_at
            actors.insert(
                0, ctx.declarant.model_copy(update={"role": "actor" if doing else "mentioned"})
            )
        in_sentence = [a for a in amounts if s <= a.start < e]
        chosen = in_sentence or amounts
        amount = chosen[0].money if chosen else None
        location = f"{ctx.prefix}L{line_of(mention.start)}"
        events.append(
            _build_event(
                ctx,
                location,
                mention.event_date,
                etype,
                actors,
                amount,
                _describe(etype, sentence, amount, ctx, first_person is not None, actors),
                _clip(sentence, _collapse(mention.raw)),
            )
        )
    undated = []
    for rel in relative:
        s, e = sentence_of(rel.start)
        undated.append(
            UndatedMention(
                raw=rel.raw,
                source=SourceRef(
                    doc_id=ctx.doc_id,
                    location=f"{ctx.prefix}L{line_of(rel.start)}",
                    quote=_clip(para[s:e], rel.raw),
                ),
            )
        )
    return events, undated


def extract(
    doc: LoadedDocument, cast: Cast, date_order: str = "DMY", threshold: int = 88
) -> ExtractionResult:
    """Extract dated events, undated mentions and warnings from one document."""
    names = {m.canonical_id: m.name for m in cast.members}
    events: list[Event] = []
    undated: list[UndatedMention] = []
    warnings: list[ExtractionWarning] = []
    for page_no, page in enumerate(doc.pages, start=1):
        prefix = f"p{page_no} " if doc.file_type == "pdf" else ""
        lines = normalise(page).split("\n")
        for number, line in find_injection_lines("\n".join(lines)):
            warnings.append(
                ExtractionWarning(
                    kind="possible_prompt_injection",
                    location=f"{prefix}L{number}",
                    quote=_clip(line),
                    note=_INJECTION_NOTE,
                )
            )
            lines[number - 1] = ""  # excluded from extraction; line numbers stay stable
        blocks = split_blocks("\n".join(lines))
        email = is_email(blocks)
        heading = next((b.lines[0] for b in blocks if b.kind == "heading"), "")
        declarant = find_declarant("\n".join(lines), cast, threshold)
        ctx = _Ctx(
            doc.doc_id, cast, names, date_order, threshold, prefix, email, heading,
            declarant=declarant,
        )  # fmt: skip
        if email:  # an email body inherits the header's people as context
            header_events = _record_events(blocks[0], ctx, True, date_order)
            context = header_events[0].actors if header_events else []
            ctx = replace(
                ctx,
                email_actors=tuple(
                    Actor(canonical_id=a.canonical_id, raw=a.raw, role="mentioned") for a in context
                ),
            )
        for index, block in enumerate(blocks):
            if block.kind == "record":
                events += _record_events(block, ctx, index == 0, date_order)
            elif block.kind == "paragraph":
                new_events, new_undated = _paragraph(block, ctx, date_order)
                events += new_events
                undated += new_undated
    return ExtractionResult(
        events=_dedupe_events(events),
        undated_mentions=_dedupe_mentions(undated),
        warnings=warnings,
    )


def _dedupe_events(events: list[Event]) -> list[Event]:
    """Keep the first of events sharing (type, date, amount) within one document."""
    seen: set[tuple[str, object, object]] = set()
    kept: list[Event] = []
    for event in events:
        key = (event.event_type, event.date.value, event.amount)
        if event.date.value is not None and key in seen:
            continue
        seen.add(key)
        kept.append(event)
    return kept


def _dedupe_mentions(mentions: list[UndatedMention]) -> list[UndatedMention]:
    seen: set[tuple[str, str]] = set()
    out: list[UndatedMention] = []
    for m in mentions:
        key = (m.source.location, m.raw.casefold())
        if key not in seen:
            seen.add(key)
            out.append(m)
    return out
