"""Check that the documentation points at things that exist.

Run: uv run python scripts/check_docs.py        (CI runs this; exit 1 lists every problem)
Checks README.md, RUNBOOK.md, SECURITY.md and docs/**/*.md:
  1. every relative Markdown link and image resolves to a file or folder in the repo;
  2. every `evidence/...` path written in backticks exists;
  3. every `tests/...py::test_name` reference points at a test that is defined in that file.
Links inside fenced code blocks are ignored (they are examples). Web links are not fetched.
"""

import argparse
import re
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
TOP_LEVEL = ("README.md", "RUNBOOK.md", "SECURITY.md")
FENCE = re.compile(r"^(```|~~~).*?^\1[ \t]*$", re.MULTILINE | re.DOTALL)
LINK = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
EVIDENCE = re.compile(r"`(evidence/[A-Za-z0-9_./-]+\.[A-Za-z0-9]+)`")
TEST_REF = re.compile(r"`(tests/[A-Za-z0-9_/]+\.py)::([A-Za-z0-9_]+)`")
EXTERNAL = ("http://", "https://", "mailto:", "#")


def documents(root: Path) -> list[Path]:
    found = [root / name for name in TOP_LEVEL if (root / name).is_file()]
    found += sorted((root / "docs").rglob("*.md")) if (root / "docs").is_dir() else []
    return found


def check_file(path: Path, root: Path) -> list[str]:
    """Return one message per broken reference in `path`."""
    text = FENCE.sub("", path.read_text(encoding="utf-8"))
    rel = path.relative_to(root).as_posix()
    problems: list[str] = []
    for target in LINK.findall(text):
        if target.startswith(EXTERNAL):
            continue
        clean = unquote(target.split("#", 1)[0])
        base = root if clean.startswith("/") else path.parent
        if not (base / clean.lstrip("/")).exists():
            problems.append(f"{rel}: broken link {target}")
    for ref in EVIDENCE.findall(text):
        if not (root / ref).is_file():
            problems.append(f"{rel}: missing evidence file {ref}")
    for file, name in TEST_REF.findall(text):
        test_file = root / file
        if not test_file.is_file():
            problems.append(f"{rel}: missing test file {file}")
        elif not re.search(rf"^\s*(async\s+)?def {re.escape(name)}\(", test_file.read_text("utf-8"),
                           re.MULTILINE):  # fmt: skip
            problems.append(f"{rel}: {file} has no test named {name}")
    return problems


def check(root: Path) -> list[str]:
    return [problem for path in documents(root) for problem in check_file(path, root)]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    problems = check(args.root)
    for problem in problems:
        sys.stderr.write(problem + "\n")
    if problems:
        sys.stderr.write(f"{len(problems)} documentation problem(s)\n")
        return 1
    sys.stdout.write(f"docs ok ({len(documents(args.root))} files checked)\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
