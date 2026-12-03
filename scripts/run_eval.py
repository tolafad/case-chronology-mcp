"""Run the pipeline on the sample case for two match windows and score both (reproducible).

Run: uv run python scripts/run_eval.py
Writes evidence/eval/window-30.csv, window-45.csv and results.json. The pipeline runs in-process
(domain + infra, no MCP). Any CSV saved under evals/runs/ (for example Claude's own answer, see
docs/eval-llm-protocol.md) is scored too and listed under "llm_runs". Never hand-edit the output.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "evals"))  # evals/ is not a package; this is how scripts import it

from score import load_case, load_gold, score  # noqa: E402  (needs the path set above)

from case_chronology.config import Settings  # noqa: E402
from case_chronology.domain.chronology.builder import build_case_chronology  # noqa: E402
from case_chronology.domain.chronology.render_csv import render_csv  # noqa: E402
from case_chronology.infra.cast_loader import load_cast  # noqa: E402
from case_chronology.infra.store import LocalDocumentSource  # noqa: E402

WINDOWS = (30, 45)  # 30 is the default (ADR-002); 45 shows the false-alarm trade-off


def run(case: Path, gold_path: Path, out: Path, runs: Path) -> dict[str, object]:
    settings = Settings(root=case)  # type: ignore[call-arg]  # other fields have defaults
    source = LocalDocumentSource(settings)
    cast = load_cast(settings.root)
    docs = [source.get(doc_id) for doc_id in source.list_ids()]
    names = {m.canonical_id: m.name for m in cast.members}
    gold, data = load_gold(gold_path), load_case(case)
    out.mkdir(parents=True, exist_ok=True)

    results: dict[str, object] = {"gold": "evals/gold.yaml", "case": "sample_case", "runs": {}}
    pipeline: dict[str, object] = {}
    for window in WINDOWS:
        chron = build_case_chronology(
            docs, cast, settings.date_order, settings.name_match_threshold, window
        )
        text = render_csv(chron, names)
        (out / f"window-{window}.csv").write_text(text, encoding="utf-8", newline="")
        pipeline[f"window_{window}"] = {"window_days": window, **score(text, gold, data)}
    results["runs"] = pipeline

    llm: dict[str, object] = {}
    for path in sorted(runs.glob("*.csv")) if runs.is_dir() else []:
        llm[path.name] = score(path.read_text(encoding="utf-8-sig"), gold, data)
    results["llm_runs"] = llm
    (out / "results.json").write_text(
        json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", type=Path, default=ROOT / "sample_case")
    parser.add_argument("--gold", type=Path, default=ROOT / "evals" / "gold.yaml")
    parser.add_argument("--out", type=Path, default=ROOT / "evidence" / "eval")
    parser.add_argument("--runs", type=Path, default=ROOT / "evals" / "runs")
    args = parser.parse_args(argv)
    results = run(args.case, args.gold, args.out, args.runs)
    sys.stderr.write(f"wrote {args.out} ({len(results['llm_runs'])} LLM runs scored)\n")  # type: ignore[arg-type]
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
