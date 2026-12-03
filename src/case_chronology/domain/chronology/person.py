"""Who knew what, when: resolve a name to a cast person, then filter a chronology (pure)."""

import re

from rapidfuzz import fuzz

from case_chronology.domain.errors import CaseError
from case_chronology.domain.models import (
    ActorRole,
    Cast,
    CastMember,
    Chronology,
    ChronologyEntry,
    PersonEntry,
    PersonTimeline,
)

# A tuple (not a set) because the order *is* the rule: the first role found wins.
ROLE_PRECEDENCE: tuple[ActorRole, ...] = ("sender", "actor", "recipient", "mentioned")
_TITLE_PREFIX = re.compile(r"^(?:mr|mrs|ms|miss|dr)\.?\s+", re.IGNORECASE)


def _names(member: CastMember) -> list[str]:
    return [member.name, *member.aliases]


def _fail(message: str, cast: Cast) -> CaseError:
    """Errors list the cast's people: they come from the case's own cast file, not documents."""
    people = ", ".join(m.name for m in cast.members if m.kind == "person") or "none"
    return CaseError("INVALID_INPUT", f"{message} Known people: {people}.")


def _only(matches: list[CastMember], query: str, cast: Cast) -> CastMember | None:
    """The single match, None for no match; several equally good matches are an error."""
    if len(matches) > 1:
        names = ", ".join(m.name for m in matches)
        raise _fail(f"'{query}' matches more than one person ({names}).", cast)
    if matches and matches[0].kind != "person":
        raise _fail(f"'{matches[0].name}' is an organisation, not a person.", cast)
    return matches[0] if matches else None


def resolve_person(name: str, cast: Cast, threshold: int) -> CastMember:
    """Exact name/alias, then surname, then fuzzy (WRatio >= threshold). Never guesses."""
    query = " ".join(name.split())
    stripped = _TITLE_PREFIX.sub("", query)  # "Mr Feld" -> "Feld"
    key = stripped.casefold()
    if not key:
        raise _fail("Give the name of a person.", cast)

    exact = [m for m in cast.members if key in {n.casefold() for n in _names(m)}]
    if found := _only(exact, query, cast):
        return found

    surnamed = [
        m for m in cast.members if m.kind == "person" and m.name.split()[-1].casefold() == key
    ]
    if found := _only(surnamed, query, cast):
        return found

    # Organisations take part here only so that "Kestrel" is reported as an organisation
    # instead of falling through to "not found".
    scores = {
        m.canonical_id: max(fuzz.WRatio(key, n.casefold()) for n in _names(m)) for m in cast.members
    }
    best = max(scores.values(), default=0)
    if best >= threshold:
        found = _only([m for m in cast.members if scores[m.canonical_id] == best], query, cast)
        if found:
            return found
    raise _fail(f"No person matching '{query}' in this case.", cast)


def _roles(entry: ChronologyEntry, canonical_id: str) -> list[ActorRole]:
    present = {a.role for v in entry.versions for a in v.actors if a.canonical_id == canonical_id}
    return [r for r in ROLE_PRECEDENCE if r in present]


def _knew(entry: ChronologyEntry, canonical_id: str) -> bool:
    # any(<generator>) is Java's stream().anyMatch(...). Written out as a loop for readability.
    for v in entry.versions:
        for a in v.actors:
            if a.canonical_id != canonical_id:
                continue
            if v.event_type == "COMMUNICATION" and a.role in ("sender", "recipient"):
                return True
            if v.event_type == "MEETING" and a.role == "actor":
                return True
    return False


def person_timeline(chronology: Chronology, member: CastMember) -> PersonTimeline:
    """Entries where any version names the person, in chronology order (undated last)."""
    rows: list[PersonEntry] = []
    for entry in chronology.entries:  # already sorted by build(); keeping that order
        roles = _roles(entry, member.canonical_id)
        if not roles:
            continue
        rows.append(
            PersonEntry(
                entry=entry,
                roles=roles,
                role=roles[0],
                knew=_knew(entry, member.canonical_id),
                acted="sender" in roles or "actor" in roles,
            )
        )
    counts = {
        "entries": len(rows),
        "knew": sum(r.knew for r in rows),  # bool is an int in Python: True sums as 1
        "acted": sum(r.acted for r in rows),
    }
    return PersonTimeline(person=member, entries=rows, counts=counts)
