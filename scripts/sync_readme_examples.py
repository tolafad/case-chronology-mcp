"""Copy examples from evidence/ and docs/ into README.md and RUNBOOK.md between markers.

Run: uv run python scripts/sync_readme_examples.py          (rewrite the files)
     uv run python scripts/sync_readme_examples.py --check  (exit 1 if a file is out of date)

A block looks like this in a Markdown file; everything between the two comments is replaced:

    <!-- sync:conflict:start -->
    ...generated...
    <!-- sync:conflict:end -->

Every example the README shows comes from a generated file (CLAUDE.md: evidence is never typed by
hand). Each block below is a small function from the repo root to Markdown text.
"""

import argparse
import json
import re
import sys
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TARGETS = ("README.md", "RUNBOOK.md")
PERSON_ROW_MARKERS = ("[D04 ", "[D05 ")  # the 10 March instruction and the disputed payment


class SyncError(Exception):
    """A source file or section is missing: say so instead of writing a half-empty block."""


def _read(root: Path, rel: str) -> str:
    path = root / rel
    if not path.is_file():
        raise SyncError(f"missing source file {rel}")
    return path.read_text(encoding="utf-8").replace("\r\n", "\n")


def conflict(root: Path) -> str:
    """The first conflict section of the example chronology, heading included."""
    text = _read(root, "evidence/example-chronology.md")
    match = re.search(r"^(### .+?)(?=^### |^## )", text.split("## Conflicts needing review")[-1],
                      re.MULTILINE | re.DOTALL)  # fmt: skip
    if "## Conflicts needing review" not in text or match is None:
        raise SyncError("no conflict section in evidence/example-chronology.md")
    return match.group(1).strip()


def person_rows(root: Path) -> str:
    """Table header plus the rows for the 10 March instruction and the disputed payment."""
    lines = _read(root, "evidence/example-person-feld.md").splitlines()
    header = [i for i, line in enumerate(lines) if line.startswith("| Date |")]
    if not header:
        raise SyncError("no table in evidence/example-person-feld.md")
    table = [line for line in lines[header[0] :] if line.startswith("|")]
    rows = [r for r in table[2:] if any(m in r for m in PERSON_ROW_MARKERS)]
    if len(rows) != len(PERSON_ROW_MARKERS):
        raise SyncError("expected one person-timeline row per marker")
    return "\n".join([*table[:2], *rows])


def diagram(root: Path) -> str:
    """The Mermaid diagram from docs/architecture.md (single source for README and design doc)."""
    match = re.search(r"```mermaid\n.*?\n```", _read(root, "docs/architecture.md"), re.DOTALL)
    if match is None:
        raise SyncError("no mermaid block in docs/architecture.md")
    return match.group(0)


def layers(root: Path) -> str:
    """The layer table from docs/architecture.md."""
    lines = _read(root, "docs/architecture.md").splitlines()
    start = [i for i, line in enumerate(lines) if line.startswith("| Layer |")]
    if not start:
        raise SyncError("no layer table in docs/architecture.md")
    rows: list[str] = []
    for line in lines[start[0] :]:
        if not line.startswith("|"):
            break
        rows.append(line)
    return "\n".join(rows)


def decisions(root: Path) -> str:
    """The ADR table from docs/decisions.md, with links re-pointed from docs/ to the repo root."""
    lines = [ln for ln in _read(root, "docs/decisions.md").splitlines() if ln.startswith("|")]
    if len(lines) < 3:
        raise SyncError("no ADR table in docs/decisions.md")
    return "\n".join(line.replace("](adr/", "](docs/adr/") for line in lines)


def audit_sample(root: Path) -> str:
    """One successful call and one refused call from the generated audit sample."""
    rows = [
        json.loads(line)
        for line in _read(root, "evidence/audit-sample.jsonl").splitlines()
        if line.strip()
    ]
    ok = next((r for r in rows if r["outcome"] == "ok" and r["tool"] == "search_documents"), None)
    bad = next((r for r in rows if r["error_code"] == "DOC_NOT_FOUND"), None)
    if ok is None or bad is None:
        raise SyncError("evidence/audit-sample.jsonl lacks a search call or a DOC_NOT_FOUND call")
    dump = [json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in (ok, bad)]
    return "```json\n" + "\n".join(dump) + "\n```"


BLOCKS: dict[str, Callable[[Path], str]] = {
    "conflict": conflict,
    "person-rows": person_rows,
    "diagram": diagram,
    "layers": layers,
    "decisions": decisions,
    "audit-sample": audit_sample,
}
MARKER = re.compile(
    r"(<!-- sync:(?P<name>[a-z-]+):start -->\n)(?P<body>.*?)(\n<!-- sync:(?P=name):end -->)",
    re.DOTALL,
)


def sync_text(text: str, root: Path) -> str:
    """Return `text` with every sync block regenerated; unknown block names are an error."""

    def replace(match: re.Match[str]) -> str:
        name = match.group("name")
        if name not in BLOCKS:
            raise SyncError(f"unknown sync block {name!r}")
        return f"{match.group(1)}{BLOCKS[name](root)}{match.group(4)}"

    return MARKER.sub(replace, text)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="report stale files, change nothing")
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    stale: list[str] = []
    try:
        for name in TARGETS:
            path = args.root / name
            if not path.is_file():
                continue
            old = path.read_text(encoding="utf-8")
            new = sync_text(old.replace("\r\n", "\n"), args.root)
            if new != old.replace("\r\n", "\n"):
                stale.append(name)
                if not args.check:
                    path.write_text(new, encoding="utf-8", newline="\n")
    except SyncError as exc:
        sys.stderr.write(f"error: {exc}\n")
        return 2
    if args.check and stale:
        sys.stderr.write(f"stale: {', '.join(stale)}: run scripts/sync_readme_examples.py\n")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
