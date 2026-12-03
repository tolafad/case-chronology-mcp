# Decisions

One line per decision; detail in `docs/adr/`. Newest last.

| ADR | Date | Decision | Status |
|---|---|---|---|
| [001](adr/001-person-timeline-tool.md) | 2026-12-02 | `person_timeline` is a separate tool that reports each person's role (sender, recipient, actor, mentioned) | Accepted |
| [002](adr/002-match-window-fail-toward-review.md) | 2026-12-02 | 30-day candidate window, date never in the similarity score, fail toward review | Accepted |
| [003](adr/003-date-order-and-ambiguity.md) | 2026-12-02 | DMY default via `CASE_DATE_ORDER`; ambiguous numeric dates always flagged | Accepted |
| [004](adr/004-prompt-injection-trap.md) | 2026-12-02 | Include a prompt-injection trap document; documents are evidence, not instructions | Accepted |
| [005](adr/005-read-only-outputs.md) | 2026-12-02 | `build_chronology` returns strings; the docx export is the only, gated, write | Accepted |
| [006](adr/006-ports-and-adapters-layout.md) | 2026-12-03 | Layered layout: pure `domain/`, I/O in `infra/`, MCP only in `server.py`, enforced by a test | Accepted |
