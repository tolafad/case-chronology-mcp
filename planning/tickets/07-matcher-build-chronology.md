# Ticket 07: Matcher + `build_chronology` (conflict detection)

**Tier:** Must · **Depends on:** 06 · **ADRs:** 002, 005, 007

The core of the project and the demo's highlight.

## Prompt

```
Read CLAUDE.md, docs/architecture.md, docs/adr/002, 005 and 007, and evals/TRAPS.md.
Implement Ticket 07: same-event matching, conflict detection, rendering and build_chronology.

## domain/chronology/matcher.py (ADR-007)
- Named constants at the top: COMMS_MATCH=80, COMMS_POSSIBLE=60, TEXT_MATCH=60,
  TEXT_POSSIBLE=40, OVERLAP_MIN=0.5, MAX_CLUSTER=4.
- Candidates: same event_type, different doc_id, both dated, |date difference| <= window days.
  The date is never an input to similarity.
- TRANSFER: equal Money → match; different amounts → never; amount missing on one side and
  people/org overlap >= 0.5 → possible.
- COMMUNICATION: same sender canonical_id and token_sort_ratio(description) >= 80 → match;
  >= 60 → possible; different or unknown senders → never.
- Others: people overlap coefficient |A∩B|/min(|A|,|B|) >= 0.5 (organisations only when neither
  side has people) required; then same day-precision date OR token_set_ratio of the source
  paragraphs >= 60 → match; 40–60 → possible.
- Undated events: never matched; cross-reference as possible only if they would "match" by the
  rules above ignoring the window.
- Union-find over matches. Clusters > MAX_CLUSTER → keep the entry but add a note
  "Large cluster — check grouping".
- Return pair decisions with reasons (for tests and for the notes column).

## domain/chronology/builder.py
- `build(events, warnings, window_days) -> Chronology` with entries, flagged (injection
  warnings), stats {entries, merged, conflicts, possible_duplicates, undated, flagged}.
- Classify each cluster: all dates equal → MERGED (single event → OK); compatible precision
  (day inside a month-precision date) → MERGED + note; different dates → CONFLICT,
  conflict_fields ["date"]; possible pairs → separate entries, POSSIBLE_DUPLICATE,
  related_entry_ids both ways; no date → UNDATED.
- sort_date = earliest version date. Sort by (sort_date, entry_id); undated last.
- entry_id = first 12 hex chars of sha1 of the sorted event_ids — stable across runs and input order.
- Notes: "Date format ambiguous: read as 3 Apr 2024; could be 4 Mar 2024", "Approximate date",
  and the matcher's reason for MERGED/CONFLICT.

## domain/chronology/render_md.py
- Heading "Chronology (draft for lawyer review)", a line with document count and generated
  timestamp (passed in, not read from the clock inside domain).
- Main table: Date | Event | People | Sources | Status. Dates "14 Mar 2024"; approximate "≈";
  ambiguous "⚠". Sources as [D05 p1 L4]. Status for conflicts exactly
  "CONFLICT – needs lawyer review".
- Section "Conflicts needing review": for each conflict, every version with date, quote and citation.
- Sections "Possible duplicates", "Could not be dated" (UNDATED entries + undated mentions that
  contain an event keyword), "Flagged content" (injection warnings, "not followed").
- Pipe characters and newlines inside cells escaped.

## domain/chronology/render_csv.py
- One row per version: entry_id, status, date, date_raw, precision, approximate, ambiguous,
  event_type, description, people, amount_minor, currency, doc_id, location, quote,
  conflict_fields, related_entry_ids, notes. Lists joined with ";".
- Use the csv module (RFC 4180). Formula-injection guard: any cell starting with = + - @ or a tab
  is prefixed with "'" (a lawyer will open this in Excel).

## Tool
- build_chronology(doc_ids: list[DocId] | None = None, format: "markdown"|"csv"|"both" = "both")
  → {markdown?, csv?, stats}. Unknown doc_id → DOC_NOT_FOUND. Returns strings only (ADR-005).

## Tests (tests/domain/test_matcher.py, test_builder.py, test_render.py) on the real sample case
- T1: D01 + D02 meeting → one MERGED entry citing both.
- T2: D05 + D06 → one CONFLICT entry, conflict_fields ["date"], versions 14 Mar and ≈21 Mar.
- T4: D07 → UNDATED entry.
- T5: D08 entry has the ambiguity note.
- T6: D09 and D10 → two separate OK entries. With window_days=45 they become one CONFLICT
  (window-sensitivity test, documents ADR-002).
- T7: no entry dated 2 May 2024; "Flagged content" lists D12.
- T8: D13 + D14 resignation → one CONFLICT (30 Apr vs 7 May).
- Negative pairs never matched: D04/D05 (instruction vs execution), D04/D08 (different
  senders), D05/D09 (different amounts), D14 Received (COMMUNICATION) vs D13 resignation.
- The markdown contains "CONFLICT – needs lawyer review" for exactly the T2 and T8 entries.
  If any other conflict appears, do NOT tune thresholds blindly: print the pair decision,
  explain it in your summary, and stop for review.
- Determinism: shuffled input order → byte-identical markdown and CSV.
- Every CSV row's quote verifies against its document (verify_quote).
- CSV round-trips through csv.reader; a description starting "=SUM(" is escaped.
- Synthetic test: 6 mutually matching events → note "Large cluster — check grouping".
- Server test: build_chronology for the sample case returns stats with conflicts == 2.

## Evidence
scripts/generate_example_chronology.py writes evidence/example-chronology.md and .csv for the
sample case (fixed timestamp argument so output is reproducible). Run it and commit the output.

## Done when
All Definition-of-Done checks pass; README gets an "Example output" section that embeds the
T2 conflict excerpt from evidence/example-chronology.md; status table and .claude/status.md
updated. Commit: "feat: matcher and build_chronology with conflict detection (ticket 07)".
Do not push.
```
