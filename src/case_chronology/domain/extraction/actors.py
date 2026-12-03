"""Find people and organisations in text using the cast list (pure, deterministic).

Matching runs in a fixed order and an earlier step's match is never overridden by a later one:
exact names/aliases, title + surname, organisation short names, fuzzy names, unknown titled people.
"""

import re
from dataclasses import dataclass
from email.utils import getaddresses
from typing import Literal

from rapidfuzz import fuzz

from case_chronology.domain.models import Cast, CastMember

Kind = Literal["person", "organisation"]
_TITLE = r"(?:Mr|Mrs|Ms|Miss|Dr)\.?"
_NAME_WORD = r"[A-Z][a-z'’-]+"
_TITLED = re.compile(
    rf"(?<!\w){_TITLE}\s+(?:(?P<first>{_NAME_WORD})\s+)?(?P<last>{_NAME_WORD})(?!\w)"
)
_TITLE_BEFORE = re.compile(rf"(?<!\w){_TITLE}\s+$")
_CAP_RUN = re.compile(r"[A-Z][A-Za-z'’.-]*(?:[ \t]+[A-Z][A-Za-z'’.-]*)*")
_ORG_CUT = re.compile(r"\s*(?:\(.*?\)|\b(?:Ltd|Limited|plc|& Co)\b.*)$", re.IGNORECASE)
_TITLE_WORDS = {"mr", "mrs", "ms", "miss", "dr", "mr.", "mrs.", "ms.", "dr."}


@dataclass(frozen=True)
class ActorMention:
    start: int
    end: int
    raw: str
    canonical_id: str | None
    kind: Kind


def _name_pattern(name: str) -> str:
    """Word-bounded pattern for a name; spaces match any whitespace so a line wrap still hits."""
    body = r"\s+".join(re.escape(word) for word in name.split())
    return rf"(?<!\w){body}(?!\w)"


def _free(claimed: list[tuple[int, int]], start: int, end: int) -> bool:
    return all(end <= s or start >= e for s, e in claimed)


def _surname(member: CastMember) -> str:
    return member.name.split()[-1].casefold()


def _org_short_names(member: CastMember) -> list[str]:
    """'Kestrel Trading Ltd (BVI)' -> ['Kestrel Trading', 'Kestrel']."""
    trimmed = _ORG_CUT.sub("", member.name).strip()
    names = [trimmed] if trimmed and trimmed != member.name else []
    first = trimmed.split()[0] if trimmed else ""
    if len(first) >= 4 and first not in names:
        names.append(first)
    return names


def find_actors(text: str, cast: Cast, threshold: int = 88) -> list[ActorMention]:
    """People and organisations mentioned in `text`, ordered by position."""
    found: list[ActorMention] = []
    claimed: list[tuple[int, int]] = []

    def add(start: int, end: int, member: CastMember | None) -> None:
        claimed.append((start, end))
        found.append(
            ActorMention(
                start,
                end,
                text[start:end],
                member.canonical_id if member else None,
                member.kind if member else "person",
            )
        )

    # 1. Exact, case-insensitive, word-bounded names and aliases, longest first.
    exact = sorted(
        ((n, m) for m in cast.members for n in [m.name, *m.aliases]),
        key=lambda nm: (-len(nm[0]), nm[0]),
    )
    for name, member in exact:
        for hit in re.finditer(_name_pattern(name), text, re.IGNORECASE):
            if _free(claimed, hit.start(), hit.end()):
                start = hit.start()
                if member.kind == "person" and (t := _TITLE_BEFORE.search(text[:start])):
                    start = t.start()  # "Mr Marcus Feldt": cite the title too
                add(start, hit.end(), member)

    # 2. Title + surname, resolved only when exactly one cast person has that surname.
    people = [m for m in cast.members if m.kind == "person"]

    def by_surname(word: str) -> CastMember | None:
        matches = [p for p in people if _surname(p) == word.casefold()]
        return matches[0] if len(matches) == 1 else None

    unresolved: list[re.Match[str]] = []
    for hit in _TITLED.finditer(text):
        if not _free(claimed, hit.start(), hit.end()):
            continue
        if last_match := by_surname(hit["last"]):
            add(hit.start(), hit.end(), last_match)
        elif hit["first"] and (first_match := by_surname(hit["first"])):
            # "Mr Feld Raman" style run-on: keep only the title and the first word.
            add(hit.start(), hit.start("first") + len(hit["first"]), first_match)
        else:
            unresolved.append(hit)

    # 3. Organisation short names derived from the cast.
    shorts = sorted(
        ((n, m) for m in cast.members if m.kind == "organisation" for n in _org_short_names(m)),
        key=lambda nm: (-len(nm[0]), nm[0]),
    )
    for name, member in shorts:
        for hit in re.finditer(_name_pattern(name), text, re.IGNORECASE):
            if _free(claimed, hit.start(), hit.end()):
                add(hit.start(), hit.end(), member)

    # 4. Fuzzy: capitalised 2-3 word sequences close to a known name or alias.
    known = [(n.casefold(), m) for m in cast.members for n in [m.name, *m.aliases]]
    scored: list[tuple[float, int, int, CastMember]] = []
    for run in _CAP_RUN.finditer(text) if known else []:
        words = [
            (w.start() + run.start(), w.end() + run.start())
            for w in re.finditer(r"\S+", run.group(0))
        ]
        for size in (3, 2):
            for i in range(len(words) - size + 1):
                window = words[i : i + size]
                if text[window[0][0] : window[0][1]].casefold() in _TITLE_WORDS:
                    continue
                start, end = window[0][0], window[-1][1]
                cand = text[start:end].casefold()
                best = max(((fuzz.ratio(cand, n), m) for n, m in known), key=lambda t: t[0])
                if best[0] >= threshold:
                    scored.append((best[0], start, end, best[1]))
    for _score, start, end, member in sorted(scored, key=lambda t: (-t[0], t[1], -(t[2] - t[1]))):
        if _free(claimed, start, end):
            add(start, end, member)

    # 5. Titled names we cannot place in the cast are real people we do not know: keep them,
    #    but never invent an identity.
    for hit in unresolved:
        if _free(claimed, hit.start(), hit.end()):
            add(hit.start(), hit.end(), None)

    return sorted(found, key=lambda a: (a.start, a.end))


def parse_address_list(value: str) -> list[str]:
    """Display names from an email header: 'A B <a@x>, c@y' -> ['A B', 'c']."""
    names: list[str] = []
    for name, addr in getaddresses([value]):
        label = name.strip() or addr.split("@", 1)[0].strip()
        if label:
            names.append(label)
    return names
