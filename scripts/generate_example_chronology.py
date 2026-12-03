"""Write evidence/example-chronology.md and .csv for the sample case (reproducible).

Run: uv run python scripts/generate_example_chronology.py [--generated-at "2026-12-03 00:00 UTC"]
The timestamp is an argument (not the clock) so the committed evidence never changes by itself.
Never hand-edit the output (CLAUDE.md).
"""

import argparse
import sys
from pathlib import Path

from case_chronology.config import Settings
from case_chronology.domain.chronology.builder import build_case_chronology
from case_chronology.domain.chronology.render_csv import render_csv
from case_chronology.domain.chronology.render_md import render_markdown
from case_chronology.infra.cast_loader import load_cast
from case_chronology.infra.store import LocalDocumentSource

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_STAMP = "2026-12-03 00:00 UTC"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--generated-at", default=DEFAULT_STAMP)
    parser.add_argument("--case", type=Path, default=ROOT / "sample_case")
    parser.add_argument("--out", type=Path, default=ROOT / "evidence")
    args = parser.parse_args(argv)

    settings = Settings(root=args.case)  # type: ignore[call-arg]  # other fields have defaults
    source = LocalDocumentSource(settings)
    cast = load_cast(settings.root)
    docs = [source.get(doc_id) for doc_id in source.list_ids()]
    chron = build_case_chronology(
        docs, cast, settings.date_order, settings.name_match_threshold, settings.match_window_days
    )
    names = {m.canonical_id: m.name for m in cast.members}
    args.out.mkdir(parents=True, exist_ok=True)
    md = render_markdown(chron, names, len(docs), args.generated_at)
    # newline="" keeps the CSV's CRLF line endings exactly as rendered.
    (args.out / "example-chronology.md").write_text(md, encoding="utf-8", newline="\n")
    (args.out / "example-chronology.csv").write_text(
        render_csv(chron, names), encoding="utf-8", newline=""
    )
    sys.stderr.write(f"wrote {args.out} stats={chron.stats}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
