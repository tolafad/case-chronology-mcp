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
  .mcp.json.example. Must tier code-complete. Pushed.
- Ticket 08 Desktop review done (2026-12-03): server-only vs server+skill runs compared; evidence in
  evidence/ticket-08-claude-desktop-*.png (cropped) and the with-skill PDF; README section added;
  SKILL.md observations rule tightened. Pushed.
- Ticket 09: person_timeline (resolve_person, person_timeline, render_person_markdown, tool,
  evidence/example-person-feld.md). Pushed.
- Ticket 10: export_chronology_docx (infra/export_docx.py, config validation: output_dir exists and
  is outside root, tool, scripts/generate_example_docx.py, evidence/example-chronology.docx).
  Committed locally; not pushed.

## Next
- Ticket 11: evals (planning/tickets/11-evals.md). Not started; start only when asked.

## Waiting on Tola
- Manual check: run the MCP Inspector (needs Node.js) and save evidence/ticket-04-inspector.png.
- Review Ticket 10, then say "push".
- Open evidence/example-chronology.docx in Word, screenshot page 2 as evidence/example-docx-page2.png
  (check the red conflict rows, the repeated header row and the Page X of Y footer), then tell me so
  the README can link it.
- Optional: Inspector screenshot evidence/ticket-04-inspector.png.

## Parked for Ticket 11 (evals)
- D11 L50 (Wren's 20 Apr email) extracts with a generic description and wrong people.
- D13 vs D14 similarity margin is thin (67 vs threshold 60).
