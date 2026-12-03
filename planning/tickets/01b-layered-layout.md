# Ticket 01b: Layered layout (domain / infra) + docs structure

**Tier:** Must · **Status:** Not started · **ADR:** [006](../../docs/adr/006-ports-and-adapters-layout.md)

Refactor only: no behaviour change, no new tools.

## Prompt

```
Read CLAUDE.md (it has just been updated) and docs/adr/006-ports-and-adapters-layout.md.
Implement Ticket 01b: move the Ticket 1 code into the layered layout. This is a refactor:
no behaviour changes and no new tools.

## Moves
- src/case_chronology/models.py  -> src/case_chronology/domain/models.py
- src/case_chronology/errors.py  -> src/case_chronology/domain/errors.py
- Create src/case_chronology/domain/__init__.py, domain/extraction/__init__.py,
  domain/chronology/__init__.py, infra/__init__.py (empty packages with a one-line docstring
  saying what belongs there).
- config.py and server.py stay at the package root.
- Use `git mv` so history is kept. Update every import (src and tests). Do NOT leave
  re-export shims at the old paths.
- Move tests to mirror src: tests/domain/test_models.py, tests/domain/test_errors.py (add a
  small test for CaseError codes if none exists), tests/test_config.py, tests/test_server.py.

## Architecture test
Create tests/test_architecture.py that parses every .py file under src/case_chronology with
`ast` (no importing) and asserts:
1. Files under domain/ import nothing from: mcp, case_chronology.infra, case_chronology.server,
   case_chronology.config, os, pathlib, io, shutil, subprocess, socket, requests, httpx;
   and contain no call to the builtin `open(`.
2. Files under infra/ import nothing from: mcp, case_chronology.server.
3. Only server.py imports mcp.
Handle both `import x` and `from x import y`, including relative imports (resolve `from ..infra`
against the file's package). Failure messages must name the file, line and forbidden import.
Add a self-test: a parametrised test that runs the checker on small in-memory source strings
and proves it catches each kind of violation (absolute import, from-import, relative import,
open() call), so the guard itself is tested.

## Repo structure
- Create empty folders with .gitkeep: evidence/, scripts/.
- Do NOT create or edit anything in docs/, planning/ or .claude/ — those were added by the
  planning chat. Read them, don't change them (except .claude/status.md at the end).

## README
Add a "Status" section with a table: Ticket | Description | Status. Rows for 01 (Done),
01b (Done), 02–15 (Not started) using the names in planning/tickets/README.md. Add a
"Documentation" section linking docs/architecture.md, docs/decisions.md and planning/tickets/.

## Done when
- All Definition-of-Done checks in CLAUDE.md pass; show pytest, ruff and mypy output.
- `git status` shows the moves as renames.
- Temporarily add `import os` to domain/models.py, run tests/test_architecture.py, show it
  failing with a clear message, then remove it and show it passing.
- .claude/status.md updated (done / next / waiting on Tola).
- Commit: "refactor: layered domain/infra layout (ticket 01b)". Do not push.
- In your summary, explain Python packaging points that differ from Java (packages vs
  folders, __init__.py, relative imports, why no shims).
```
