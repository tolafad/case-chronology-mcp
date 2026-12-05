# Tickets

One file per ticket. Each file is a ready-to-paste Claude Code prompt. Tickets 01–15 were written
Must → Should → Could (the tier is in each file); tickets 16–25 are the next phase (OAuth, the
Chronology Workbench, live verification, TypeScript PDFs). Status here is a snapshot; the live
record is the README status table and `.claude/status.md`.

Later tickets may be revised after earlier ones are reviewed; the planning chat updates the
file before it is run.

| # | Ticket | Status | Depends on | File |
|---|---|---|---|---|
| 01 | Project scaffold, config, models, CI | Done | — | [01-project-scaffold.md](01-project-scaffold.md) |
| 01b | Layered layout (domain / infra) + docs structure | Done | 01 | [01b-layered-layout.md](01b-layered-layout.md) |
| 02 | Synthetic sample case + trap map | Done | 01b | [02-sample-case.md](02-sample-case.md) |
| 03 | CaseStore, path security, audit logging | Done | 02 | [03-store-security-audit.md](03-store-security-audit.md) |
| 04 | `list_documents`, `read_document`, `search_documents`, `case://index` | Done | 03 | [04-document-tools.md](04-document-tools.md) |
| 05 | Date, amount and actor parsing | Done | 03 | [05-date-actor-amount-parsing.md](05-date-actor-amount-parsing.md) |
| 06 | Event extraction + `extract_events` | Done | 04, 05 | [06-extract-events.md](06-extract-events.md) |
| 07 | Matcher + `build_chronology` (conflict detection) | Done | 06 | [07-matcher-build-chronology.md](07-matcher-build-chronology.md) |
| 08 | MCP prompt, SKILL.md, client config | Done | 07 | [08-prompt-skill-config.md](08-prompt-skill-config.md) |
| 09 | `person_timeline` | Done | 07 | [09-person-timeline.md](09-person-timeline.md) |
| 10 | `export_chronology_docx` | Done | 07 | [10-export-docx.md](10-export-docx.md) |
| 11 | Evals: gold set, scorer, results table | Done | 07 | [11-evals.md](11-evals.md) |
| 12 | README, RUNBOOK, SECURITY, demo prep | Done | 08–11 | [12-docs-runbook.md](12-docs-runbook.md) |
| 13 | HTTP transport with bearer auth (+ OAuth design) | Done | 08 | [13-http-transport-auth.md](13-http-transport-auth.md) |
| 14 | Microsoft Graph (OneDrive/SharePoint) connector | Done | 03, 04 | [14-graph-connector.md](14-graph-connector.md) |
| 15 | TypeScript version of `search_documents` | Done | 04 | [15-typescript-tool.md](15-typescript-tool.md) |
| 16 | OAuth 2.1 on the HTTP transport (resource server, Keycloak for local tests) | Planned | 13 | [16-oauth-http-transport.md](16-oauth-http-transport.md) |
| 17 | Workbench backend (FastAPI + MCP client over stdio) | Planned | 08 | [17-workbench-backend.md](17-workbench-backend.md) |
| 18 | Workbench page skeleton | Planned | 17 | [18-workbench-page-skeleton.md](18-workbench-page-skeleton.md) |
| 19 | Conflicts and citations UI | Planned | 18 | [19-conflicts-citations-ui.md](19-conflicts-citations-ui.md) |
| 20 | Ask Claude panel (tool-use loop, SSE) | Planned | 17 | [20-ask-claude-panel.md](20-ask-claude-panel.md) |
| 21 | Exports and audit view | Planned | 19 | [21-exports-audit-view.md](21-exports-audit-view.md) |
| 22 | Workbench browser test, README and demo script | Planned | 18–21 | [22-workbench-tests-docs.md](22-workbench-tests-docs.md) |
| 23 | HTTP mode tested with Claude Code | Planned | 16 | [23-http-with-claude-code.md](23-http-with-claude-code.md) |
| 24 | Graph connector run against a real Microsoft 365 tenant | Planned | 14 | [24-graph-live-tenant-run.md](24-graph-live-tenant-run.md) |
| 25 | TypeScript version: PDF support first | Planned | 15 | [25-typescript-pdf-support.md](25-typescript-pdf-support.md) |
