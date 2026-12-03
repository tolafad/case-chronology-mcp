# ADR-003: Day-month-year default, ambiguity always flagged

- **Status:** Accepted
- **Date:** 2026-12-02

## Context
`03/04/2024` is 3 April in the UK and 4 March in the US. A one-month error in a fraud chronology can
reverse cause and effect (did the money move before or after the board was told?). Only numeric dates
where both parts are <= 12 are ambiguous; `14/03/2024`, `2024-03-14` and "14 March 2024" are not.

## Options
1. Always DMY — silently wrong for US-origin documents.
2. Always MDY — silently wrong for UK documents.
3. Configurable default + ambiguity flag.
4. Infer the order per document from an unambiguous date in the same document.

## Decision
Option 3: `CASE_DATE_ORDER` (default `DMY`). Ambiguous dates get `ambiguous=True` and the output shows
e.g. "(date format ambiguous: read as 3 Apr; could be 4 Mar)". `raw` keeps the original text.

## Consequences
- Slightly noisier output, never a silent guess.
- The firm works across London, New York and offshore jurisdictions, so the default must be configurable.
- Option 4 is listed as a next step in the README.
