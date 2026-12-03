# ADR-002: 30-day match window, fail toward review

- **Status:** Accepted
- **Date:** 2026-12-02

## Context
Matching compares pairs of events to decide whether two documents describe the same event. Without a
limit, every Brightwater→Kestrel transfer is compared with every other one, and twelve monthly
GBP 50,000 payments would collapse into one event with twelve "conflicting" dates.

The date cannot be part of the similarity score: a conflict *is* one event described with two different
dates. If "dates are close" raised the score, a bigger disagreement would look like two separate events
and the conflict would never be flagged.

## Options

| Window | 14 Mar vs 21 Mar (real conflict) | 1 Mar vs 1 Apr retainers (different events) | 2-month misremembering |
|---|---|---|---|
| 7 days | caught (on the edge) | kept separate | missed silently |
| 30 days | caught | false alarm | missed |
| 90 days | caught | false alarm | caught |

No window avoids every mistake. A false alarm costs a paralegal a couple of minutes. A missed conflict
can reach a witness bundle and cost credibility at trial.

## Decision
- The window limits candidate pairs only; the date never adds to the similarity score.
- Default `CASE_MATCH_WINDOW_DAYS=30`, configurable.
- When uncertain, flag for review (`CONFLICT` or `POSSIBLE_DUPLICATE`) rather than decide silently.

## Consequences
- Recurring equal payments inside the window produce false alarms. In the sample case the retainers
  (D09 1 March, D10 1 April) are 31 days apart, just outside the 30-day window, so they stay separate.
  The evaluation includes a window-sensitivity run (30 vs 45 days) that shows the false alarm appearing
  at 45 days, which demonstrates the trade-off with real output.
- Amount matching stops differently sized payments (GBP 50k vs GBP 2.4m) from colliding (ADR-007).
- *Amended 2026-12-03:* the original scoring rule (actor Jaccard + description) is replaced by
  type-specific evidence in ADR-007. The window and fail-toward-review principle are unchanged.
- The trade-off is stated in the README with eval numbers.
