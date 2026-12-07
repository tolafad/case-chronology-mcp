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
| [007](adr/007-type-specific-match-evidence.md) | 2026-12-03 | Same-event matching uses type-specific evidence (amount for transfers, sender for communications, people overlap coefficient otherwise); amends ADR-002 | Accepted |
| [008](adr/008-extraction-units.md) | 2026-12-03 | Extract from key: value record blocks and prose paragraphs; date label sets type; relative dates unresolved | Accepted |
| [009](adr/009-http-transport-and-auth.md) | 2026-12-04 | Optional streamable HTTP transport: bearer token checked by hash (default), or OAuth 2.1 resource-server mode (`CASE_AUTH_MODE`, amended 2026-12-05); SDK Host/Origin checks; no unauthenticated mode | Accepted, OAuth implemented |
| [010](adr/010-graph-connector.md) | 2026-12-04 | Read-only Microsoft Graph source: app-only, `Sites.Selected`, one folder, re-checked parent on every read, token only to the Graph host | Accepted |
| [011](adr/011-typescript-search-and-parity.md) | 2026-12-05 | Only `search_documents` in TypeScript (.txt/.md), ported line for line, with a 15-query parity script run in CI | Accepted |
| [012](adr/012-workbench-backend-as-mcp-client.md) | 2026-12-07 | The Workbench backend is an MCP client over stdio, reusing the server Claude Desktop uses; search terms and names go in POST bodies | Accepted |
| [013](adr/013-workbench-page.md) | 2026-12-07 | Workbench page in plain JavaScript under a same-origin CSP; rows parsed from the CSV, undated and flagged sections from the Markdown | Accepted |

ADR-002 and ADR-004 were amended on 2026-12-03 (window sensitivity note; injection detector).
