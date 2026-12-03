# Ticket 10: `export_chronology_docx` — lawyer-ready Word export

**Tier:** Should · **Depends on:** 07 (09 optional) · **ADR:** 005

The only write in the system.

## Prompt

```
Read CLAUDE.md and docs/adr/005-read-only-outputs.md. Implement Ticket 10: the Word export.

## Config
- Settings validation: when allow_write is True, output_dir must exist, be a directory, and NOT be
  inside CASE_ROOT (exports must never be mixed into the evidence folder).

## infra/export_docx.py (python-docx)
- `export(chronology, matter_name, output_dir, now) -> Path`:
  - Filename: "<slug>-chronology-<YYYYMMDD-HHMMSS>.docx", slug = lowercase [a-z0-9-] from
    matter_name, max 60 chars, never empty ("matter" fallback). Never overwrite: add "-2", "-3"…
  - Write to a temp file in output_dir, then os.replace to the final name (atomic).
  - Resolve the final path and assert it is inside output_dir.
- Content:
  1. Title page: matter name, "Chronology of events", generated date (UTC, from `now`), number of
     documents, and the notice: "DRAFT prepared with automated assistance for lawyer review. Every
     entry cites its source. Conflicts are flagged, not resolved."
  2. Legend: what CONFLICT, POSSIBLE DUPLICATE, ≈ (approximate) and ⚠ (ambiguous) mean.
  3. Main table with header row repeated on each page: Date | Event | People | Source.
     Source cell: "[D05 p1 L4]" plus the quote in italics.
     CONFLICT entries: one row per version, cells shaded light red, and a bold
     "CONFLICT – needs lawyer review" line in the Event cell of the first row.
     POSSIBLE_DUPLICATE rows shaded light amber.
  4. Sections "Could not be dated" and "Flagged content".
  5. Footer: matter name and "Page X of Y" (PAGE / NUMPAGES fields).

## Tool
- export_chronology_docx(matter_name: str (1..120), doc_ids: list[DocId] | None = None)
  → {path, entries, conflicts}. When CASE_ALLOW_WRITE is false → WRITE_DISABLED and nothing is
  written. Audited (the path is fine to log; content is not).

## Tests
- Write disabled → WRITE_DISABLED, output_dir unchanged.
- output_dir inside CASE_ROOT → Settings validation error.
- Enabled: file created inside output_dir; reopen with python-docx: title text, table header
  "Date | Event | People | Source", the T2 conflict rows have the red shading and the CONFLICT
  text, the undated section lists D07, flagged content lists D12.
- matter_name "../../evil" → file still inside output_dir with a safe slug.
- Two exports in the same second → two files, no overwrite.
- Deterministic content for a fixed `now`.

## Evidence
scripts/generate_example_docx.py writes evidence/example-chronology.docx (fixed `now`). Add a
screenshot of page 2 as evidence/example-docx-page2.png (Tola, manually).

## Done when
All Definition-of-Done checks pass; README section "Word export" with the screenshot; status table
and .claude/status.md updated. Commit: "feat: Word export of the chronology (ticket 10)".
```
