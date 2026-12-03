"""The committed example output must match what the script generates today (ADR-005 evidence)."""

from pathlib import Path

from generate_example_chronology import DEFAULT_STAMP, main

ROOT = Path(__file__).resolve().parent.parent


def test_committed_evidence_is_current(tmp_path: Path) -> None:
    assert main(["--out", str(tmp_path), "--generated-at", DEFAULT_STAMP]) == 0
    for name in ("example-chronology.md", "example-chronology.csv", "example-person-feld.md"):
        fresh = (tmp_path / name).read_bytes().replace(b"\r\n", b"\n")
        committed = (ROOT / "evidence" / name).read_bytes().replace(b"\r\n", b"\n")
        assert fresh == committed, f"{name} is stale: run scripts/generate_example_chronology.py"


def test_readme_excerpt_matches_the_evidence() -> None:
    evidence = (ROOT / "evidence" / "example-chronology.md").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    excerpt = readme.split("## Example output")[1].split("## Setup")[0]
    conflict = evidence.split("## Conflicts needing review\n\n")[1].split("\n### ")[0].strip()
    assert conflict in excerpt


def test_readme_person_timeline_rows_match_the_evidence() -> None:
    evidence = (ROOT / "evidence" / "example-person-feld.md").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    excerpt = readme.split("## Who knew what, when")[1].split("## Claude Desktop review")[0]
    rows = [r for r in excerpt.splitlines() if r.startswith("| ") and "Payment" in r]
    assert len(rows) == 2
    assert all(row in evidence for row in rows)
