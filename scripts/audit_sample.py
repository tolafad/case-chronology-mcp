"""Run a scripted session against the sample case and save the audit log it produced.

Run: uv run python scripts/audit_sample.py
Calls the real server in-process through an MCP client (no subprocess), then writes
evidence/audit-sample.jsonl. It FAILS, and writes nothing, if any audit line contains 21 or more
consecutive characters of any sample document: that is the "no document text in the audit log"
rule (CLAUDE.md, security rules) checked mechanically. Timestamps and durations are real, so the
file differs on every run; tests/test_audit_sample.py checks its shape and content, not its bytes.
Never hand-edit the output.
"""

import argparse
import asyncio
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

from mcp.shared.memory import create_connected_server_and_client_session
from pydantic import AnyUrl

from case_chronology import server
from case_chronology.config import Settings
from case_chronology.infra.store import LocalDocumentSource

ROOT = Path(__file__).resolve().parent.parent
WINDOW = 21  # "longer than 20 characters" (Ticket 12)


def _norm(text: str) -> str:
    """Collapse whitespace and case so a quote still matches after JSON escaping or wrapping."""
    return " ".join(text.split()).casefold()


def find_leaks(lines: list[str], document_texts: list[str]) -> list[tuple[int, str]]:
    """Return (line number, leaked snippet) for each audit line that copies WINDOW characters.

    Every WINDOW-character slice of every document goes in a set (sets are hash tables, like Java's
    HashSet), then each slice of each audit line is looked up: cheap, and exact.
    """
    seen: set[str] = set()
    for text in document_texts:
        flat = _norm(text)
        seen.update(flat[i : i + WINDOW] for i in range(max(len(flat) - WINDOW + 1, 0)))
    leaks: list[tuple[int, str]] = []
    for number, line in enumerate(lines, start=1):
        flat = _norm(line)
        for i in range(max(len(flat) - WINDOW + 1, 0)):
            if flat[i : i + WINDOW] in seen:
                leaks.append((number, flat[i : i + WINDOW]))
                break
    return leaks


async def _session() -> None:
    async with create_connected_server_and_client_session(server.mcp) as client:
        listing = json.loads((await client.call_tool("list_documents", {})).content[0].text)  # type: ignore[union-attr]
        ids = [d["doc_id"] for d in listing["documents"]]
        by_prefix = {i.split("_")[0]: i for i in ids}
        calls: list[tuple[str, dict[str, object]]] = [
            ("list_documents", {"doc_type": "spreadsheet"}),  # INVALID_INPUT
            ("read_document", {"doc_id": by_prefix["D01"], "page": 1}),
            ("read_document", {"doc_id": "../outside"}),  # INVALID_INPUT, nothing is opened
            ("read_document", {"doc_id": "no_such_doc"}),  # DOC_NOT_FOUND
            ("search_documents", {"query": "Kestrel invoice", "max_results": 5}),
            ("extract_events", {"doc_id": by_prefix["D12"]}),  # reports the flagged line
            ("build_chronology", {"format": "markdown"}),
            ("person_timeline", {"person": "Marcus Feld"}),
            ("export_chronology_docx", {"matter_name": "Sample matter"}),  # WRITE_DISABLED
        ]
        for name, args in calls:
            await client.call_tool(name, args)
        await client.read_resource(AnyUrl("case://index"))


def run(case: Path, out: Path) -> int:
    for key in [k for k in os.environ if k.startswith("CASE_")]:
        del os.environ[key]  # a developer's own CASE_* settings must not change the sample
    with tempfile.TemporaryDirectory() as tmp:
        log_path = Path(tmp) / "audit.jsonl"
        settings = Settings(root=case, audit_log=log_path)
        server.configure(settings)
        asyncio.run(_session())
        lines = log_path.read_text(encoding="utf-8").splitlines()
        source = LocalDocumentSource(settings)
        texts = ["\n".join(source.get(i).pages) for i in source.list_ids()]
        leaks = find_leaks(lines, texts)
        if leaks:
            for number, _snippet in leaks:  # the text itself is not echoed
                sys.stderr.write(f"error: audit line {number} contains document text\n")
            return 1
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(log_path, out)
    sys.stderr.write(f"wrote {out} ({len(lines)} lines, no document text)\n")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", type=Path, default=ROOT / "sample_case")
    parser.add_argument("--out", type=Path, default=ROOT / "evidence" / "audit-sample.jsonl")
    args = parser.parse_args(argv)
    return run(args.case, args.out)


if __name__ == "__main__":
    raise SystemExit(main())
