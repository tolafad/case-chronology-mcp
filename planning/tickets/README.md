# Tickets

One file per ticket, Must → Should → Could. Each file is a ready-to-paste Claude Code prompt.
Status lives in the README status table and `.claude/status.md`.

Later tickets may be revised after earlier ones are reviewed; the planning chat updates the
file before it is run.

| # | Ticket | Tier | Depends on | File |
|---|---|---|---|---|
| 01 | Project scaffold, config, models, CI | Must | — | [01-project-scaffold.md](01-project-scaffold.md) |
| 01b | Layered layout (domain / infra) + docs structure | Must | 01 | [01b-layered-layout.md](01b-layered-layout.md) |
| 02 | Synthetic sample case + trap map | Must | 01b | [02-sample-case.md](02-sample-case.md) |
| 03 | CaseStore, path security, audit logging | Must | 02 | [03-store-security-audit.md](03-store-security-audit.md) |
| 04 | `list_documents`, `read_document`, `search_documents`, `case://index` | Must | 03 | [04-document-tools.md](04-document-tools.md) |
| 05 | Date, amount and actor parsing | Must | 03 | [05-date-actor-amount-parsing.md](05-date-actor-amount-parsing.md) |
| 06 | Event extraction + `extract_events` | Must | 04, 05 | [06-extract-events.md](06-extract-events.md) |
| 07 | Matcher + `build_chronology` (conflict detection) | Must | 06 | [07-matcher-build-chronology.md](07-matcher-build-chronology.md) |
| 08 | MCP prompt, SKILL.md, client config | Must | 07 | [08-prompt-skill-config.md](08-prompt-skill-config.md) |
| 09 | `person_timeline` | Should | 07 | [09-person-timeline.md](09-person-timeline.md) |
| 10 | `export_chronology_docx` | Should | 07 | [10-export-docx.md](10-export-docx.md) |
| 11 | Evals: gold set, scorer, results table | Should | 07 | [11-evals.md](11-evals.md) |
| 12 | README, RUNBOOK, SECURITY, demo prep | Docs | 08–11 | [12-docs-runbook.md](12-docs-runbook.md) |
| 13 | HTTP transport with bearer auth (+ OAuth design) | Could | 08 | [13-http-transport-auth.md](13-http-transport-auth.md) |
| 14 | Microsoft Graph (OneDrive/SharePoint) connector | Could | 03, 04 | [14-graph-connector.md](14-graph-connector.md) |
| 15 | TypeScript version of `search_documents` | Could | 04 | [15-typescript-tool.md](15-typescript-tool.md) |
