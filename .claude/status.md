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
  .mcp.json.example. Must tier code-complete. Committed locally (21d9447); not pushed yet.
- Ticket 08 Desktop review done (2026-12-03): server-only vs server+skill runs compared; evidence in
  evidence/ticket-08-claude-desktop-*.png (cropped) and the with-skill PDF; README section added;
  SKILL.md observations rule tightened. Docs changes are uncommitted until Tola has reviewed them.

## Next
- Ticket 09: person_timeline (planning/tickets/09-person-timeline.md).

## Waiting on Tola
- Manual check: run the MCP Inspector (needs Node.js) and save evidence/ticket-04-inspector.png.
- Review the uncommitted Ticket 08 docs changes (README section, SKILL.md, .gitignore, evidence files),
  then say "commit" and later "push" (Ticket 08 commit 21d9447 plus the docs commit).
- Optional: Inspector screenshot evidence/ticket-04-inspector.png.

## Parked for Ticket 11 (evals)
- D11 L50 (Wren's 20 Apr email) extracts with a generic description and wrong people.
- D13 vs D14 similarity margin is thin (67 vs threshold 60).
