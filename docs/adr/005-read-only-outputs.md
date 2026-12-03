# ADR-005: Read-only outputs; the docx export is the only write

- **Status:** Accepted
- **Date:** 2026-12-02

## Context
Every copy of client data written to disk is something to secure, track and eventually delete.

## Options
1. `build_chronology` returns Markdown and CSV as strings in the tool result.
2. `build_chronology` also writes `chronology.md` / `.csv` to an output folder.

| | Strings only | Writes files |
|---|---|---|
| Security | Server cannot modify the filesystem unless explicitly enabled | Write access from day one, bigger attack surface |
| Confidential data | Nothing persists outside the case folder | Copies accumulate and need their own controls |
| Large matters | Large tool results use context | Path + summary scales better |
| Testing | Pure function | Needs temp folders |

## Decision
Option 1. The only write is `export_chronology_docx`, to `CASE_OUTPUT_DIR`, only when
`CASE_ALLOW_WRITE=true`, and audit-logged.

## Consequences
- The security story is one sentence: read-only unless `CASE_ALLOW_WRITE=true`, and then only to `CASE_OUTPUT_DIR`.
- Large matters are a documented limitation; write mode returning a path plus summary is a next step.
