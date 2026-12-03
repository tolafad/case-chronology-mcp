"""Write evidence/example-chronology.docx for the sample case (reproducible).

Run: uv run python scripts/generate_example_docx.py [--now 2026-12-03T00:00:00+00:00]
`now` is an argument (not the clock) so the committed file's content never changes by itself.
Never hand-edit the output (CLAUDE.md).
"""

import argparse
import shutil
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from case_chronology.config import Settings
from case_chronology.domain.chronology.builder import build_case_chronology
from case_chronology.infra.cast_loader import load_cast
from case_chronology.infra.export_docx import export
from case_chronology.infra.store import LocalDocumentSource

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_NOW = "2026-12-03T00:00:00+00:00"
MATTER = "Brightwater Holdings Ltd v Feld & Others"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--now", default=DEFAULT_NOW, help="ISO 8601 timestamp with offset")
    parser.add_argument("--case", type=Path, default=ROOT / "sample_case")
    parser.add_argument("--out", type=Path, default=ROOT / "evidence")
    args = parser.parse_args(argv)
    now = datetime.fromisoformat(args.now)
    if now.tzinfo is None:
        now = now.replace(tzinfo=UTC)

    settings = Settings(root=args.case)  # type: ignore[call-arg]  # other fields have defaults
    source = LocalDocumentSource(settings)
    cast = load_cast(settings.root)
    docs = [source.get(doc_id) for doc_id in source.list_ids()]
    chron = build_case_chronology(
        docs, cast, settings.date_order, settings.name_match_threshold, settings.match_window_days
    )
    names = {m.canonical_id: m.name for m in cast.members}
    args.out.mkdir(parents=True, exist_ok=True)
    # export() picks a timestamped name; render into a scratch folder and give it a stable one.
    with tempfile.TemporaryDirectory() as scratch:
        made = export(chron, MATTER, Path(scratch), now, names=names, document_count=len(docs))
        shutil.move(made, args.out / "example-chronology.docx")
    sys.stderr.write(f"wrote {args.out / 'example-chronology.docx'} stats={chron.stats}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
