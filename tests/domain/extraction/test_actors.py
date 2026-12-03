from pathlib import Path

import pytest

from case_chronology.domain.extraction.actors import find_actors, parse_address_list
from case_chronology.infra.cast_loader import load_cast

CAST = load_cast(Path(__file__).resolve().parents[3] / "sample_case")


def ids(text: str, threshold: int = 88) -> list[str | None]:
    return [a.canonical_id for a in find_actors(text, CAST, threshold)]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Mr Marcus Feldt came to my desk", "marcus_feld"),
        ("Mr Marcus Feld came to my desk", "marcus_feld"),
        ("Mr Feld said no", "marcus_feld"),
        ("M. Feld said no", "marcus_feld"),
        ("MF approved it", "marcus_feld"),
        ("Ms Raman asked", "priya_raman"),
        ("P. Raman asked", "priya_raman"),
        ("Priya Raman asked", "priya_raman"),
        ("Mr Osei replied", "daniel_osei"),
        ("Ms Carver processed it", "helen_carver"),
        ("Mr Wren raised a query", "tomasz_wren"),
        ("marcus feld left", "marcus_feld"),
    ],
)
def test_people_resolved(text: str, expected: str) -> None:
    assert ids(text) == [expected]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Kestrel Trading Ltd (BVI)", "kestrel"),
        ("Kestrel Trading", "kestrel"),
        ("Kestrel", "kestrel"),
        ("Brightwater", "brightwater"),
        ("Harbourline", "harbourline"),
        ("Larkfield & Co", "larkfield"),
        ("Larkfield", "larkfield"),
    ],
)
def test_organisations(text: str, expected: str) -> None:
    (a,) = find_actors(f"Paid to {text} today", CAST, 88)
    assert (a.canonical_id, a.kind) == (expected, "organisation")


def test_common_words_are_not_people() -> None:
    assert ids("The Board met and the Chair spoke; the Bank agreed") == []


def test_unknown_titled_person_has_no_identity() -> None:
    (a,) = find_actors("Mr John Smith attended", CAST, 88)
    assert (a.canonical_id, a.kind, a.raw) == (None, "person", "Mr John Smith")


def test_fuzzy_misspelling() -> None:
    (a,) = find_actors("Marcus Feldd attended", CAST, 88)
    assert a.canonical_id == "marcus_feld"
    assert ids("Marcus Feldd attended", threshold=99) == []


def test_ambiguous_surname_not_resolved() -> None:
    from case_chronology.domain.models import Cast, CastMember

    cast = Cast(
        members=[
            CastMember(canonical_id="a", name="Ann Reed", kind="person"),
            CastMember(canonical_id="b", name="Bob Reed", kind="person"),
        ]
    )
    (m,) = find_actors("Mr Reed spoke", cast, 88)
    assert m.canonical_id is None


def test_positions_and_order() -> None:
    text = "Priya Raman wrote to Mr Feld about Kestrel."
    found = find_actors(text, CAST, 88)
    assert [text[a.start : a.end] for a in found] == ["Priya Raman", "Mr Feld", "Kestrel"]
    assert [a.canonical_id for a in found] == ["priya_raman", "marcus_feld", "kestrel"]


def test_title_included_in_span_for_exact_name() -> None:
    (a,) = find_actors("Mr Marcus Feldt", CAST, 88)
    assert a.raw == "Mr Marcus Feldt"


def test_empty_cast() -> None:
    from case_chronology.domain.models import Cast

    assert find_actors("Mr John Smith and Kestrel", Cast(), 88)[0].canonical_id is None


def test_address_list_d04_headers() -> None:
    assert parse_address_list("Priya Raman <priya.raman@brightwater.example>") == ["Priya Raman"]
    assert parse_address_list("Marcus Feld <marcus.feld@brightwater.example>") == ["Marcus Feld"]
    assert parse_address_list("Helen Carver <helen.carver@brightwater.example>") == ["Helen Carver"]


def test_address_list_multiple_and_bare() -> None:
    value = 'Ann Lee <a@x.example>, "Bob, Jr" <b@x.example>, c.d@y.example'
    assert parse_address_list(value) == ["Ann Lee", "Bob, Jr", "c.d"]
    assert parse_address_list("") == []


def test_name_split_across_a_line_wrap_still_resolves() -> None:
    (a,) = find_actors("on the instructions of Mr Marcus\n   Feldt, who", CAST, 88)
    assert a.canonical_id == "marcus_feld"
