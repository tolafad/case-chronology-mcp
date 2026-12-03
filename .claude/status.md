# Status

_Last updated: 2026-12-03._

## Done
- Ticket 01: project scaffold (config, errors, models, empty FastMCP server, CI Ubuntu + Windows).
- Design approved; ADR-001 to ADR-006 in docs/adr/; docs/architecture.md, docs/decisions.md.
- CLAUDE.md revised for the layered layout (ADR-006) and the expanded definition of done.
- Ticket 01b: domain/ + infra/ layout, tests/test_architecture.py, README status table. Pushed.
- Repo https://github.com/tolafad/case-chronology-mcp is PUBLIC; 01 and 01b are pushed.
- Ticket 02: synthetic sample case (14 docs + cast.yaml), scripts/make_sample_pdf.py, evals/TRAPS.md,
  tests/test_sample_case.py. Pushed.
- Ticket 03: LocalDocumentSource (path guard), cast loader, AuditLog + @audited (fails closed),
  stderr logging, domain summarise(); CASE_LOG_LEVEL added. Pushed.
- Ticket 04: list_documents, read_document, search_documents, case://index; server wiring
  (AppContext, error translation, @audited). Pushed.
- Ticket 05: pure parsers (dates, amounts, actors) in domain/extraction/; EventDate.approximate;
  header dates now use find_dates. Pushed.
- Ticket 06: block splitter, injection detector, event extraction (record blocks + prose),
  verify_quote, extract_events tool. Pushed.
- Ticket 07: matcher (type-specific rules), builder (MERGED/CONFLICT/POSSIBLE_DUPLICATE/UNDATED),
  markdown + CSV renderers, build_chronology tool, evidence/example-chronology.{md,csv}.
  Sample case yields exactly 2 conflicts (T2, T8). Pushed.
- Ticket 08: draft_chronology prompt, skills/case-chronology/SKILL.md, docs/setup-claude.md,
  .mcp.json.example. Must tier code-complete. Committed locally; push after Tola's end-to-end review.

## Next
- Ticket 09: person_timeline (planning/tickets/09-person-timeline.md).

## Waiting on Tola
- Manual check: run the MCP Inspector (needs Node.js) and save evidence/ticket-04-inspector.png.
- Manual end-to-end check in Claude Desktop (ticket 08): install server + skill, ask for a chronology of
  Brightwater Holdings Ltd v Feld & Others; check both conflicts, D07 undated, D08 ambiguity, D12 flagged.
  Save screenshots as evidence/ticket-08-claude-desktop-*.png and share the answer for review.
- Optional: Inspector screenshot evidence/ticket-04-inspector.png.
