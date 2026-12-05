"""Parity check (ADR-011): the TypeScript search_documents must answer exactly like the Python one.

For a fixed list of queries it runs `node ts/dist/cli.js search ...` and the Python domain search
over the same sample case (restricted to .txt/.md: the TS version has no PDF support), then compares
the two results as parsed JSON. Any difference prints a diff and exits 1.

Run `npm ci && npm run build` in ts/ first. Needs Node 20+.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from case_chronology.config import Settings  # noqa: E402
from case_chronology.domain.errors import CaseError  # noqa: E402
from case_chronology.domain.search import search  # noqa: E402
from case_chronology.infra.store import LocalDocumentSource  # noqa: E402

CASE = ROOT / "sample_case"
CLI = ROOT / "ts" / "dist" / "cli.js"

# (query, max_results or None for the default of 10)
QUERIES: list[tuple[str, int | None]] = [
    ("Kestrel invoice", None),
    ("Feldt", None),
    (".*", None),
    ("(", None),
    ("≈", None),
    ("zzz-no-such-term-zzz", None),
    ("KESTREL", 3),
    ("  Kestrel   invoice  ", None),
    ("Marcus Feld", 1),
    ("transfer", 50),
    ("the", 2),
    ("£", None),
    ("2024", 5),
    ("   ", None),  # blank: both sides must refuse with the same error
    ("ß İstanbul ⅓", None),
]


def python_answer(docs: list, query: str, max_results: int) -> tuple[int, str]:
    try:
        out = search(docs, query, max_results)
    except CaseError as exc:
        return 1, f"{exc.code}: {exc.message}"
    payload = {
        "results": [
            {"doc_id": h.doc_id, "snippet": h.snippet, "line": h.line} for h in out.results
        ],
        "total_matches": out.total_matches,
        "truncated": out.truncated,
    }
    return 0, json.dumps(payload, ensure_ascii=False)


def ts_answer(query: str, max_results: int | None, audit: Path) -> tuple[int, str]:
    cmd = ["node", str(CLI), "search", query] + ([] if max_results is None else [str(max_results)])
    env = {**os.environ, "CASE_ROOT": str(CASE), "CASE_AUDIT_LOG": str(audit)}
    run = subprocess.run(  # noqa: S603 - fixed command, no shell
        cmd, env=env, capture_output=True, text=True, encoding="utf-8", check=False
    )
    return run.returncode, run.stdout.strip()


def main() -> int:
    node = shutil.which("node")
    if node is None or not CLI.is_file():
        print("parity: node or ts/dist/cli.js missing (run `npm ci && npm run build` in ts/)")
        return 2
    # Clear CASE_* so a developer's own configuration cannot change the Python side.
    for key in [k for k in os.environ if k.startswith("CASE_")]:
        del os.environ[key]
    source = LocalDocumentSource(Settings(root=CASE))  # type: ignore[call-arg]
    docs = [d for d in (source.get(i) for i in source.list_ids()) if d.file_type != "pdf"]
    failures = 0
    matches = 0
    with tempfile.TemporaryDirectory() as tmp:
        audit = Path(tmp) / "audit.jsonl"
        for query, limit in QUERIES:
            py_code, py_text = python_answer(docs, query, limit or 10)
            ts_code, ts_text = ts_answer(query, limit, audit)
            same = py_code == ts_code
            if same and py_code == 0:
                same = json.loads(py_text) == json.loads(ts_text)
                matches += json.loads(py_text)["total_matches"]
            else:
                same = same and py_text == ts_text
            print(f"{'ok  ' if same else 'DIFF'} {query!r} max={limit}")
            if not same:
                failures += 1
                print(f"  python (exit {py_code}): {py_text}")
                print(f"  ts     (exit {ts_code}): {ts_text}")
    if matches == 0:  # two empty answers would "agree" while testing nothing
        print("parity: no query matched anything; the check is not testing the search")
        return 1
    print(
        f"{len(QUERIES) - failures}/{len(QUERIES)} queries identical ({matches} matches compared)"
    )
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
