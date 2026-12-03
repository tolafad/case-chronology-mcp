# Tickets

One file per ticket, Must → Should → Could. Each file is a ready-to-paste Claude Code prompt.
Files are added as tickets are issued. Status lives in the README status table and `.claude/status.md`.

| # | Ticket | Tier | File |
|---|---|---|---|
| 01 | Project scaffold, config, models, CI | Must | [01-project-scaffold.md](01-project-scaffold.md) |
| 01b | Layered layout (domain / infra) + docs structure | Must | [01b-layered-layout.md](01b-layered-layout.md) |
| 02 | Synthetic sample case + trap map | Must | [02-sample-case.md](02-sample-case.md) |
| 03 | CaseStore, path security, audit logging | Must | — |
| 04 | `list_documents`, `read_document`, `search_documents`, `case://index` | Must | — |
| 05 | Date and actor extraction | Must | — |
| 06 | `extract_events` tool | Must | — |
| 07 | Matcher + `build_chronology` (conflict detection) | Must | — |
| 08 | MCP prompt, SKILL.md, Claude Desktop/Code config | Must | — |
| 09 | `person_timeline` | Should | — |
| 10 | `export_chronology_docx` | Should | — |
| 11 | Evals: gold set, scorer, results table | Should | — |
| 12 | README, RUNBOOK, Mermaid diagram, demo prep | Docs | — |
| 13 | HTTP transport with bearer/OAuth auth | Could | — |
| 14 | Microsoft Graph (OneDrive/SharePoint) connector | Could | — |
| 15 | TypeScript version of one tool | Could | — |
