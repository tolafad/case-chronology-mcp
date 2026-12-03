# ADR-001: `person_timeline` as a separate tool with roles

- **Status:** Accepted
- **Date:** 2026-12-02

## Context
In fraud disputes lawyers ask "what did this person know, and when?" Knowledge drives liability: if
Marcus Feld received the transfer instructions on 10 March, he cannot claim he first heard of the
payment in April. The feature must cover events a person *did* and events they were *told about*.

## Options
1. **A `person` filter on `build_chronology`.** One code path. But the output has the chronology's
   shape and cannot say how the person was involved.
2. **A separate `person_timeline` tool.** Output built for the question: each entry carries the
   person's role — `sender`, `recipient`, `actor` or `mentioned`. Reuses the chronology builder.

## Decision
Option 2.

## Consequences
- About 30 extra lines plus tests; no duplicated matching logic.
- `Actor.role` must be captured during extraction. Email headers make sender/recipient reliable;
  actor vs mentioned in free text is a heuristic, documented in the README.
- The tool description can tell Claude to use it for "what did X know" questions, and it gives the
  demo a clear "who knew what, when" moment.
