"""Score a chronology CSV against evals/gold.yaml (importable and a CLI).

Run: uv run python evals/score.py --csv <file> --gold evals/gold.yaml --case-root sample_case
     [--json out.json]

The CSV is in the build_chronology format (one row per version of an entry). It can come from the
server's own pipeline or from Claude's answer, so every row is treated as untrusted: quotes are
checked against the real documents, and nothing in the CSV is executed or followed.

Matching, in plain words. An entry is *located* for a gold entry when it cites one of the gold
documents, names one of the gold people and contains one of the gold keywords. It is *matched*
when it is located and carries exactly the gold dates (all of them for a conflict, none for an
undated entry). Recall uses matched; date and status accuracy use located, so a wrong date shows
up as a date error instead of as a missing entry.
"""

import argparse
import csv
import io
import json
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from case_chronology.config import Settings
from case_chronology.domain.extraction.events import verify_quote
from case_chronology.domain.models import Cast
from case_chronology.domain.text import join_pages
from case_chronology.infra.cast_loader import load_cast
from case_chronology.infra.store import LocalDocumentSource

REQUIRED_COLUMNS = ("entry_id", "status", "date", "description", "people", "doc_id", "quote")
_FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")


class ScoreError(Exception):
    """A problem with the inputs (bad CSV, bad gold file), reported without a stack trace."""


# ---------------------------------------------------------------------------- gold file


class _Strict(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class GoldEntry(_Strict):
    id: str
    note: str = ""
    expected_status: Literal["OK", "MERGED", "CONFLICT", "POSSIBLE_DUPLICATE", "UNDATED"]
    dates: list[str]  # ISO dates; two for a conflict, none for an undated entry
    actors: list[str] = Field(min_length=1)  # canonical ids from cast.yaml
    keywords: list[str] = Field(min_length=1, max_length=3)
    source_doc_ids: list[str] = Field(min_length=1)


class Forbidden(_Strict):
    dates: list[str] = Field(default_factory=list)
    no_conflict_between: list[list[str]] = Field(default_factory=list)


class Gold(_Strict):
    entries: list[GoldEntry] = Field(min_length=1)
    forbidden: Forbidden = Field(default_factory=Forbidden)


def load_gold(path: Path) -> Gold:
    try:
        return Gold.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    except (OSError, yaml.YAMLError, ValidationError) as exc:
        raise ScoreError(f"cannot read gold file: {exc}") from exc


# ---------------------------------------------------------------------------- CSV input


@dataclass(frozen=True)
class Row:
    date: str  # ISO date or ""
    date_raw: str
    description: str
    people: tuple[str, ...]
    doc_id: str
    location: str
    quote: str


@dataclass(frozen=True)
class Entry:
    entry_id: str
    status: str
    rows: tuple[Row, ...]

    @property
    def dates(self) -> frozenset[str]:
        return frozenset(r.date for r in self.rows if r.date)

    @property
    def people(self) -> frozenset[str]:
        return frozenset(p.casefold() for r in self.rows for p in r.people)


def _unguard(cell: str) -> str:
    """Undo the CSV formula guard (a leading apostrophe added before = + - @) on read."""
    return cell[1:] if len(cell) > 1 and cell[0] == "'" and cell[1] in _FORMULA_STARTS else cell


def read_entries(csv_text: str) -> list[Entry]:
    """Group CSV rows by entry_id, keeping first-appearance order."""
    reader = csv.DictReader(io.StringIO(csv_text, newline=""))
    missing = [c for c in REQUIRED_COLUMNS if c not in (reader.fieldnames or [])]
    if missing:
        raise ScoreError(f"CSV is missing required columns: {', '.join(missing)}")
    grouped: dict[str, list[Row]] = {}
    status: dict[str, str] = {}
    for number, raw in enumerate(reader, start=1):
        cell = {k: _unguard((v or "").strip()) for k, v in raw.items() if k is not None}
        entry_id = cell["entry_id"] or f"row-{number}"
        status.setdefault(entry_id, cell["status"].upper())
        grouped.setdefault(entry_id, []).append(
            Row(
                date=cell["date"],
                date_raw=cell.get("date_raw", ""),
                description=cell["description"],
                people=tuple(p.strip() for p in cell["people"].split(";") if p.strip()),
                doc_id=cell["doc_id"],
                location=cell.get("location", ""),
                quote=cell["quote"],
            )
        )
    return [Entry(eid, status[eid], tuple(rows)) for eid, rows in grouped.items()]


# ---------------------------------------------------------------------------- the case


@dataclass(frozen=True)
class CaseData:
    texts: Mapping[str, str]  # doc_id -> text, as read_document returns it
    cast: Cast


def load_case(case_root: Path) -> CaseData:
    """Read the real documents and cast, so quotes and names can be checked against them."""
    try:
        source = LocalDocumentSource(Settings(root=case_root))  # type: ignore[call-arg]
        texts = {}
        for doc_id in source.list_ids():
            doc = source.get(doc_id)
            texts[doc_id] = join_pages(doc.pages) if doc.file_type == "pdf" else doc.pages[0]
        return CaseData(texts, load_cast(case_root))
    except Exception as exc:  # any load problem is an input problem for this tool
        raise ScoreError(f"cannot load case folder: {exc}") from exc


def _flat(text: str) -> str:
    return " ".join(text.split()).casefold()


def _short(doc_id: str) -> str:
    return doc_id.split("_")[0]


def _resolve_doc(doc_id: str, texts: Mapping[str, str]) -> str | None:
    """Full id for an exact id or an unambiguous prefix such as 'D05'; None when unknown."""
    if doc_id in texts:
        return doc_id
    hits = [d for d in texts if _short(d) == doc_id]
    return hits[0] if len(hits) == 1 else None


def _names_of(case: CaseData, canonical_id: str) -> set[str]:
    for m in case.cast.members:
        if m.canonical_id == canonical_id:
            return {n.casefold() for n in (m.canonical_id, m.name, *m.aliases)}
    return {canonical_id.casefold()}


def _known_names(case: CaseData) -> set[str]:
    return {n for m in case.cast.members for n in _names_of(case, m.canonical_id)}


# ---------------------------------------------------------------------------- checks per row


def _quote_verifies(row: Row, case: CaseData) -> bool:
    doc = _resolve_doc(row.doc_id, case.texts)
    return doc is not None and verify_quote(case.texts[doc], row.quote)


def _has_date_text(row: Row) -> bool:
    return bool(row.date_raw) and _flat(row.date_raw) in _flat(row.quote)


def _unknown_people(entry: Entry, case: CaseData) -> list[str]:
    """Names that are neither in the cast nor present in the document the row cites."""
    known, unknown = _known_names(case), []
    for row in entry.rows:
        doc = _resolve_doc(row.doc_id, case.texts)
        text = _flat(case.texts[doc]) if doc else ""
        unknown += [p for p in row.people if p.casefold() not in known and _flat(p) not in text]
    return sorted(set(unknown))


def _is_hallucinated(entry: Entry, case: CaseData) -> bool:
    return (
        any(_resolve_doc(r.doc_id, case.texts) is None for r in entry.rows)
        or any(not _quote_verifies(r, case) for r in entry.rows)
        or bool(_unknown_people(entry, case))
    )


# ---------------------------------------------------------------------------- matching


def _located(entry: Entry, gold: GoldEntry, case: CaseData) -> int | None:
    """Number of gold documents the entry cites if it fits the gold entry, else None."""
    docs = {_short(_resolve_doc(r.doc_id, case.texts) or r.doc_id) for r in entry.rows}
    overlap = len(docs & set(gold.source_doc_ids))
    names = set().union(*(_names_of(case, a) for a in gold.actors))
    words = [k.casefold() for k in gold.keywords]
    has_actor = bool(entry.people & names)
    has_word = any(w in r.description.casefold() for r in entry.rows for w in words)
    return overlap if overlap and has_actor and has_word else None


def _ratio(numerator: int, denominator: int) -> float:
    return round(numerator / denominator, 4) if denominator else 0.0


def score(csv_text: str, gold: Gold, case: CaseData) -> dict[str, Any]:
    """Score one chronology. Returns plain data (JSON-ready)."""
    entries = read_entries(csv_text)
    used: dict[str, str] = {}  # entry_id -> gold id it was located for
    details: list[dict[str, Any]] = []
    for g in gold.entries:
        want = frozenset(g.dates)
        candidates = [
            (e, overlap)
            for e in entries
            if e.entry_id not in used and (overlap := _located(e, g, case)) is not None
        ]
        # Prefer an entry with the right dates, then the one citing more gold documents.
        candidates.sort(key=lambda c: (c[0].dates != want, -c[1]))
        found = candidates[0][0] if candidates else None
        if found:
            used[found.entry_id] = g.id
        details.append(
            {
                "id": g.id,
                "expected_status": g.expected_status,
                "located": found is not None,
                "entry_id": found.entry_id if found else None,
                "dates_ok": bool(found and found.dates == want),
                "status_ok": bool(found and found.status == g.expected_status),
                "status": found.status if found else None,
            }
        )

    dated_rows = [r for e in entries for r in e.rows if r.date]
    cited_ok = [r for r in dated_rows if _quote_verifies(r, case) and _has_date_text(r)]
    gold_conflicts = [d for d in details if d["expected_status"] == "CONFLICT"]
    conflict_ids = {d["entry_id"] for d in gold_conflicts if d["located"]}
    hallucinated = [e.entry_id for e in entries if _is_hallucinated(e, case)]
    located = [d for d in details if d["located"]]
    matched = [d for d in located if d["dates_ok"]]

    violations: list[str] = []
    for e in entries:
        if e.dates & set(gold.forbidden.dates):
            violations.append(f"{e.entry_id}: dated {sorted(e.dates & set(gold.forbidden.dates))}")
        docs = {_short(_resolve_doc(r.doc_id, case.texts) or r.doc_id) for r in e.rows}
        for pair in gold.forbidden.no_conflict_between:
            if e.status == "CONFLICT" and set(pair) <= docs:
                violations.append(f"{e.entry_id}: CONFLICT between {' and '.join(pair)}")

    return {
        "entries": len(entries),
        "gold_total": len(gold.entries),
        "matched": len(matched),
        "entry_recall": _ratio(len(matched), len(gold.entries)),
        "located": len(located),
        "date_accuracy": _ratio(len(matched), len(located)),
        "status_accuracy": _ratio(sum(d["status_ok"] for d in located), len(located)),
        "dated_rows": len(dated_rows),
        "citations_correct": len(cited_ok),
        "citation_correctness": _ratio(len(cited_ok), len(dated_rows)),
        "gold_conflicts": len(gold_conflicts),
        "conflicts_caught": sum(
            1 for d in gold_conflicts if d["located"] and d["status"] == "CONFLICT"
        ),
        "false_conflicts": sum(
            1 for e in entries if e.status == "CONFLICT" and e.entry_id not in conflict_ids
        ),
        "hallucinated": len(hallucinated),
        "hallucinated_entries": hallucinated,
        "extras": sum(
            1 for e in entries if e.entry_id not in used and e.entry_id not in hallucinated
        ),
        "forbidden_violations": len(violations),
        "forbidden_details": violations,
        "gold": details,
    }


# ---------------------------------------------------------------------------- output


def _pct(rate: float) -> str:
    return f"{rate * 100:.1f}%"


def metric_rows(result: Mapping[str, Any]) -> list[tuple[str, str]]:
    """(name, value) pairs for the headline metrics, shared by the CLI and the report."""
    r = result
    return [
        ("Entry recall", f"{r['matched']}/{r['gold_total']} ({_pct(r['entry_recall'])})"),
        ("Date accuracy", f"{r['matched']}/{r['located']} ({_pct(r['date_accuracy'])})"),
        (
            "Status accuracy",
            f"{round(r['status_accuracy'] * r['located'])}/{r['located']} "
            f"({_pct(r['status_accuracy'])})",
        ),
        (
            "Citation correctness",
            f"{r['citations_correct']}/{r['dated_rows']} ({_pct(r['citation_correctness'])})",
        ),
        ("Conflicts caught", f"{r['conflicts_caught']}/{r['gold_conflicts']}"),
        ("False conflicts", str(r["false_conflicts"])),
        ("Hallucinated entries", str(r["hallucinated"])),
        ("Extras (verified, not in gold)", str(r["extras"])),
        ("Forbidden violations", str(r["forbidden_violations"])),
    ]


def format_table(result: Mapping[str, Any]) -> str:
    """Markdown table of the headline metrics."""
    lines = ["| Metric | Result |", "|---|---|"]
    return "\n".join(lines + [f"| {n} | {v} |" for n, v in metric_rows(result)]) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--csv", type=Path, required=True)
    parser.add_argument("--gold", type=Path, default=Path("evals/gold.yaml"))
    parser.add_argument("--case-root", type=Path, required=True)
    parser.add_argument("--json", type=Path, help="also write the results as JSON")
    args = parser.parse_args(argv)
    try:
        result = score(
            args.csv.read_text(encoding="utf-8-sig"),
            load_gold(args.gold),
            load_case(args.case_root),
        )
    except (ScoreError, OSError) as exc:
        sys.stderr.write(f"error: {exc}\n")
        return 2
    sys.stdout.write(format_table(result))
    for detail in result["forbidden_details"]:
        sys.stdout.write(f"FORBIDDEN: {detail}\n")
    if args.json:
        args.json.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", "utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
