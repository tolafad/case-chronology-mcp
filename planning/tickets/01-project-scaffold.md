# Ticket 01: Project scaffold

**Tier:** Must · **Status:** Done (local commit, 2026-12-02)

Created pyproject.toml (uv, Python 3.12), `config.py`, `errors.py`, `models.py`, an empty FastMCP
`server.py`, CI for Ubuntu + Windows, `.gitattributes`, `.gitignore`, LICENSE, README stub, and tests
for config, models and server import. Followed by Ticket 01b, which moves these into the layered layout.

## Prompt as issued

```
Read CLAUDE.md first. This is a new, empty repo at C:\Users\tolaa\projects\case-chronology-mcp
on Windows. Implement Ticket 1: project scaffold. Do not build any MCP tools yet.

## Windows setup
- Run `uv python install 3.12` if Python 3.12 isn't available, then `uv python pin 3.12`.
- Add .gitattributes with `* text=auto eol=lf` (plus `*.pdf binary`, `*.docx binary`).
- Use pathlib everywhere; never hard-code "/" or "\" separators.
- Tests that create symlinks must skip cleanly on Windows when symlink creation isn't
  permitted (catch OSError and pytest.skip), never fail.
- In the README stub, show env-var examples for both PowerShell and bash.

## Create
- pyproject.toml (uv, Python 3.12, src layout, package `case_chronology`) with deps:
  mcp, pydantic>=2, pydantic-settings, rapidfuzz, pypdf, python-docx, pyyaml.
  Dev deps: pytest, pytest-cov, ruff, mypy, pip-audit, bandit, types-PyYAML, reportlab.
- config.py: Settings(BaseSettings), env prefix CASE_: root (required, existing dir), output_dir,
  allow_write=False, audit_log=./logs/audit.jsonl, max_file_mb=10 (1..100), date_order DMY|MDY,
  match_window_days=30 (0..365), name_match_threshold=88 (50..100); allow_write requires output_dir.
- errors.py: CaseError(code, message): DOC_NOT_FOUND, INVALID_INPUT, WRITE_DISABLED,
  FILE_TOO_LARGE, INTERNAL.
- models.py: DocId, SourceRef, EventDate, Actor, Money, Event, ChronologyEntry, DocumentSummary.
- server.py: FastMCP("case-chronology"), main() on stdio, nothing on stdout.
- CI on ubuntu-latest and windows-latest: uv sync, ruff, mypy, pytest + coverage, pip-audit, bandit.
- .gitignore, LICENSE (MIT), README stub.

## Tests
Config validation, DocId/Money/SourceRef/EventDate/ChronologyEntry validation, server import
writes nothing to stdout and exposes "case-chronology".

## Done when
All Definition-of-Done checks pass. One local commit: "chore: project scaffold (ticket 1)".
```
