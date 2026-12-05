Ticket 21: Exports and audit view

Read CLAUDE.md first and follow its rules (read-only by default, ADR-005; never log document text; audit lines are append-only). Depends on Ticket 19 (the conflicts and citations UI). The MCP server does not change.

## Goal
Let the user download the chronology as CSV, Markdown and Word, and see the last 50 audit entries, without weakening the read-only and no-document-text rules.

## Scope
In scope:
- Download endpoints and buttons for CSV and Markdown (from `build_chronology`) and Word (via the existing `export_chronology_docx` tool).
- A read-only audit view of the last 50 entries.

Out of scope: editing or deleting audit entries, filtering and search in the audit view, new export formats, changes to `export_chronology_docx`, uploads, the Ask panel (Ticket 20), browser tests (Ticket 22).

## Before writing code
1. Read how `export_chronology_docx` behaves: it needs `CASE_ALLOW_WRITE=true` and `CASE_OUTPUT_DIR` (outside `CASE_ROOT`), generates its own file name, and returns `{path, entries, conflicts}` or `WRITE_DISABLED`. Decide how the Word download works without letting the browser name or choose any path: the backend calls the tool, then serves that one generated file. State how the backend knows the output folder, how it confirms the file is inside it (resolve and `is_relative_to`, not a symlink), and what the user sees when writing is disabled.
2. Read the audit line format (`ts`, `tool`, `client`, `args`, `outcome`, `duration_ms`, `result_count`, `error_code`) and how the Workbench reads `CASE_AUDIT_LOG` (large files: read only the tail, never the whole file into memory; skip a half-written last line).
3. Show me a short plan (endpoints, filenames, headers, tail reading, tests) and wait for my OK.

## Requirements
- **Endpoints.** `GET /export/chronology.csv`, `GET /export/chronology.md` and `GET /export/chronology.docx` (a `POST` is fine for the Word one if it writes a file; say which and why). Optional `matter_name` (1–120 chars) for the Word title only.
- **Headers and names.** Correct `Content-Type` (`text/csv; charset=utf-8`, `text/markdown; charset=utf-8`, `application/vnd.openxmlformats-officedocument.wordprocessingml.document`), `Content-Disposition: attachment` with a fixed, safe file name: a slug of the matter name (letters, digits, hyphens, max 60) plus the date, or `chronology` when none. Never put raw user input, a path or a document id in a header. `X-Content-Type-Options: nosniff` stays on.
- **CSV safety.** The CSV keeps the formula-injection guard the server already applies (cells starting `=`, `+`, `-`, `@` are prefixed); add a test that the download still has it.
- **Word.** Uses the existing tool only. If the server answers `WRITE_DISABLED`, the endpoint returns 403 with a clear message and the button explains how to enable it (RUNBOOK section 5). The backend never writes into `CASE_ROOT` and never deletes the generated file silently (state whether it is left in `CASE_OUTPUT_DIR`, as the tool intends).
- **Review status.** The exports already carry the draft/lawyer-review wording from the server; do not strip it. The page buttons sit next to the banner text, not instead of it.
- **Audit view.** `GET /audit?limit=50` (the limit is capped at 50; a larger value is clamped or rejected with 422; state which) returns the newest entries first with only `ts`, `tool`, `args`, `client` (caller identity), `outcome`, `duration_ms`, `error_code`. It is strictly read-only: no `POST`, `PUT`, `PATCH` or `DELETE` route touches the audit file. The Workbench never opens the audit log for writing. The page renders it as a table using `textContent`.
- **No document text.** The audit data contains none by design; the endpoint also allow-lists fields so an unexpected field or a malformed line cannot leak through (a line that does not parse is skipped and counted, never echoed).
- **Caller identity.** Shows the `client` field as logged. Do not invent identities; if the field is absent on old lines, show "(not recorded)".
- Logging unchanged: method, path, status, duration only.
- No secrets, no new external requests, CSP unchanged.

## Tests (pytest)
- Each export endpoint returns 200, the right `Content-Type`, an `attachment` `Content-Disposition` with the safe name, and a non-empty body (CSV has a header row and the sample entries; Markdown contains "CONFLICT – needs lawyer review"; the Word file is a valid zip containing `word/document.xml`).
- A hostile matter name (`../../x`, `a"b`, newline, very long, non-ASCII) gives a safe fixed-pattern filename and no header injection.
- Word export with writing disabled → 403; with writing enabled (temp output dir) → file served and it lies inside the output dir.
- CSV formula guard test on a row starting with `=`.
- Audit: with a log of 120 lines returns exactly 50, newest first; `limit=1000` is clamped or 422 as designed; a corrupt or half-written line is skipped; a log containing an extra field (canary text) never returns that field; an empty or missing log returns an empty list; no route other than `GET` exists for `/audit` (405 for the rest).
- Audit lines produced by a real session against the sample case contain no document text (reuse the leak-window idea from `scripts/audit_sample.py`).
- All existing tests and evals stay green.

## Manual check / evidence
Build the chronology, download all three files, open the Word file and check it matches the page (both conflicts, undated and ambiguous items). Open the audit view and confirm it shows the recent calls including the downloads. Screenshots: `evidence/ticket-21-exports.png`, `evidence/ticket-21-audit.png` (sample data only).

## Docs
- README "Workbench" section: exports, the Word prerequisites, the audit view.
- RUNBOOK: how the audit view reads the log and what it shows; point to section 5 for enabling Word export.
- SECURITY.md: a row for download file names/headers and one for the read-only audit view, each with its test.
- Update the README status table and `.claude/status.md`.

## Done when
`uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src` and the evals are green; the manual check is done; docs are updated. Commit locally with "T21: exports and audit view". Do NOT push. Summarise what changed, the test results and anything you were unsure about.
