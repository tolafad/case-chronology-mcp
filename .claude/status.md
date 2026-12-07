# Status

_Last updated: 2026-12-07._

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
  Fixed after Tola's Word review (rows no longer split across pages, column widths). Page-2
  screenshot in README. Pushed.
- Ticket 11: evals/gold.yaml (10 entries + forbidden), evals/score.py, scripts/run_eval.py,
  scripts/build_eval_report.py, docs/evaluation-report.md, docs/eval-llm-protocol.md, README eval
  table; Claude Desktop run scored (evals/runs/). Pushed.
- Ticket 12: README rewrite, RUNBOOK.md, SECURITY.md (threat model with test references),
  scripts/audit_sample.py (evidence/audit-sample.jsonl),
  scripts/sync_readme_examples.py, scripts/check_docs.py (in CI). Pushed.
- Ticket 13: optional HTTP transport (infra/http_auth.py bearer-by-hash middleware, SDK Host/Origin checks,
  CASE_TRANSPORT/HTTP_HOST/HTTP_PORT/AUTH_TOKEN_SHA256/ALLOWED_ORIGINS/ALLOWED_HOSTS, audit `client` field,
  scripts/make_token.py, ADR-009 with the OAuth path, RUNBOOK section 6). Pushed.
- Ticket 14: read-only Microsoft Graph source (infra/graph_source.py, infra/document_loader.py shared parsing,
  CASE_SOURCE + CASE_GRAPH_*, msal + httpx, ADR-010, RUNBOOK section 6a). Mocked Graph only. Pushed.
- Ticket 15: TypeScript search_documents in ts/ (zod, MCP SDK, vitest), scripts/parity_check.py (15 queries,
  Python vs TS), CI job "typescript", ADR-011, ts/README.md. Pushed.

- Ticket 16: OAuth 2.1 resource-server mode beside bearer (CASE_AUTH_MODE, infra/oauth.py, OAuthScopeGuard, audit oauth:<sub> + client_id, Keycloak compose + realm, scripts/oauth_smoke.py, ADR-009 amendment, RUNBOOK 6b). Pushed. Manual Keycloak check done 2026-12-06 (evidence/ticket-16-401.txt, -authorised.txt, -403.txt).

- Ticket 17: Workbench backend (src/workbench, FastAPI as an MCP client; POST /search and /people/timeline; ADR-012; scripts/workbench_evidence.py). Pushed.

- Ticket 18: Workbench page (static/, rows.py, POST /chronology/rows, security headers, ADR-013, scripts/workbench_headers.py). Committed locally; not pushed.

## Next
- Tickets 01-18 built (18 not pushed). Specs for 19-25 are in planning/tickets/. Start only when asked. Possible future enhancement: structured output from build_chronology (ADR-012).

## Waiting on Tola

- Ticket 18 manual check: open http://127.0.0.1:8000/, press Build chronology, save evidence/ticket-18-page.png.
- Manual check: run the MCP Inspector (needs Node.js) and save evidence/ticket-04-inspector.png.

- Check the Mermaid diagram renders on GitHub (not checked locally).
- Optional: try the HTTP mode with Claude Code (RUNBOOK section 6); only a local smoke test with curl-style requests was run.
- Fill the TODO escalation contacts in RUNBOOK.md; enable private vulnerability reporting in the repo settings (SECURITY.md points at it).
- This machine: plain `uv sync` is blocked by Application Control when it builds the project. Use `uv sync --no-install-project`, `uv pip install hatchling editables`, `uv pip install --no-build-isolation --no-deps -e .`, then `uv run --no-sync`.
- Optional: live Microsoft 365 developer-tenant run of Ticket 14 (RUNBOOK 6a); save redacted output to evidence/graph-run.txt.
- Optional: Inspector screenshot evidence/ticket-04-inspector.png.

## Known gaps (listed in docs/evaluation-report.md, not fixed)
- Ticket 18: the page has no favicon, so every load logs one 404 (and a console error). Fix before a Ticket 22 test that expects a clean console.
- Ticket 17: the Workbench's server child runs over stdio, so its audit lines say client "stdio", like Claude Desktop's. Use a separate CASE_AUDIT_LOG for the Workbench.
- Ticket 17: POST /chronology takes no body, so another site can trigger it (not read it). Any state-changing endpoint (T21 export) must require JSON or a custom header.
- Ticket 16: 401 and 403 refusals in oauth mode are not audit-logged (rejected before @audited runs). Proposed follow-up: log outcome denied from OAuthScopeGuard.
- Ticket 16 evidence/ticket-16-authorised.txt shows an en dash as "ù" (PowerShell redirect encoding).
- D13 vs D14 similarity margin is thin (67 vs threshold 60).
