# ADR-007: Type-specific evidence for same-event matching

- **Status:** Accepted
- **Date:** 2026-12-03
- **Amends:** the scoring rule in ADR-002 (window and fail-toward-review unchanged)

## Context
Checking the design against the actual sample case showed the original single rule (same type,
actor Jaccard >= 0.5, equal amounts if present, description similarity >= 60) fails three traps:

- **T2 missed.** D06 paragraph 7 names only "Mr Marcus Feldt"; the D05 payment advice names only the
  two companies. Actor overlap is zero, so the GBP 2.4m date conflict would never be found. What ties
  them together is the amount.
- **False conflict.** The D04 email header (10 Mar, Raman → Feld, Cc Carver) and the D08 memo header
  (3 Apr, Wren → Raman) share a name and many header words, so description similarity is high.
  Two communications are the same only if the same person sent them about the same subject.
- **Jaccard punishes thin sources.** A witness paragraph naming one person against a board minute
  naming four scores 0.25 even when it describes the same meeting.

## Decision
Candidates: same event type, different documents, both dated, within the window. Then:

| Type | Match | Possible | Never |
|---|---|---|---|
| TRANSFER | same amount and currency | amount missing on one side, overlap >= 0.5 | different amounts |
| COMMUNICATION | same sender and subject/description `token_sort_ratio` >= 80 | same sender, >= 60 | different senders |
| Others | people overlap >= 0.5 and (same day-precision date or paragraph `token_set_ratio` >= 60) | overlap >= 0.5, ratio 40–60 | overlap < 0.5 |

- Overlap = overlap coefficient |A∩B| / min(|A|,|B|) on canonical people ids; organisations count only
  when neither side names a person.
- Undated events never merge; they may be cross-referenced as POSSIBLE_DUPLICATE on strong evidence.
- `conflict_fields` is therefore `["date"]`; amount disagreements are out of scope (see below).
- Thresholds are named constants in `domain/chronology/matcher.py`. Any change must be justified by
  the sample-case tests and evaluation, and recorded here.

## Consequences
- All TRAPS.md expectations become testable and are asserted in the matcher tests.
- **Limitation:** two sources giving different amounts for the same payment are shown as two separate
  transfers, not as an amount conflict. Documented in the README as a known gap and a next step.
- The rules are more explicit and easier to explain to a lawyer ("same payment = same amount between the
  same accounts") than a single blended score.
