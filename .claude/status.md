# Status

_Last updated: 2026-12-03._

## Done
- Ticket 01: project scaffold (config, errors, models, empty FastMCP server, CI Ubuntu + Windows).
- Design approved; ADR-001 to ADR-006 in docs/adr/; docs/architecture.md, docs/decisions.md.
- CLAUDE.md revised for the layered layout (ADR-006) and the expanded definition of done.
- Ticket 01b: code moved into domain/ (models, errors) and infra/ (empty); tests/test_architecture.py
  enforces the dependency rule; README status table added. Local commit only, not pushed.

## Next
- Ticket 02: synthetic sample case.

## Waiting on Tola
- Review the Ticket 01b output in the planning chat.
- Decide on the GitHub repo: a PRIVATE repo tolafad/case-chronology-mcp already exists and holds
  Ticket 01 (pushed before this plan said "public"). Make it public, or leave it private.
  Then push 01b and the planning commit once satisfied.
