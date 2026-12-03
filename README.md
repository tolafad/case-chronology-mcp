# Case Chronology MCP Server

An MCP server that lets Claude build a dated, cited chronology of events from a folder of case documents.

> **Work in progress** – scaffold only; no tools are implemented yet.

## Status

| Ticket | Description | Status |
|---|---|---|
| 01 | Project scaffold, config, models, CI | Done |
| 01b | Layered layout (domain / infra) + docs structure | Done |
| 02 | Synthetic sample case + trap map | Done |
| 03 | CaseStore, path security, audit logging | Done |
| 04 | `list_documents`, `read_document`, `search_documents`, `case://index` | Done |
| 05 | Date and actor extraction | Done |
| 06 | `extract_events` tool | Done |
| 07 | Matcher + `build_chronology` (conflict detection) | Done |
| 08 | MCP prompt, SKILL.md, Claude Desktop/Code config | Done (Desktop review recorded below) |
| 09 | `person_timeline` | Done |
| 10 | `export_chronology_docx` | Done |
| 11 | Evals: gold set, scorer, results table | Done (Claude's own run pending) |
| 12 | README, RUNBOOK, Mermaid diagram, demo prep | Not started |
| 13 | HTTP transport with bearer/OAuth auth | Not started |
| 14 | Microsoft Graph (OneDrive/SharePoint) connector | Not started |
| 15 | TypeScript version of one tool | Not started |

## Documentation

- [Architecture](docs/architecture.md)
- [Decisions](docs/decisions.md)
- [Connecting to Claude](docs/setup-claude.md)
- [Evaluation report](docs/evaluation-report.md) and the [protocol for scoring Claude's own answer](docs/eval-llm-protocol.md)
- [Tickets](planning/tickets/)

## Tools

| Tool | Inputs | Returns |
|---|---|---|
| `list_documents` | `doc_type` (optional: `email`, `witness_statement`, `minutes`, `bank_note`, `registry_note`, `memo`, `document`) | `{documents: [{doc_id, title, doc_type, doc_date, date_source, pages}]}` |
| `read_document` | `doc_id`, `page` (>=1, default 1), `page_chars` (500..8000, default 4000) | `{doc_id, page, total_pages, text}` |
| `search_documents` | `query` (1..200 chars; every word must match, literal), `max_results` (1..50, default 10) | `{results: [{doc_id, snippet, line}], total_matches, truncated}` |
| `extract_events` | `doc_id` | `{doc_id, events, undated_mentions, warnings}`: dated events with verbatim citations; relative dates ("last week") are listed, never resolved; text that addresses an AI system is flagged, not followed |
| `build_chronology` | `doc_ids` (optional list; default all), `format` (`markdown`, `csv` or `both`) | `{markdown, csv, stats}`: strings only, nothing is written to disk. Merged events keep every citation; disagreeing sources become `CONFLICT – needs lawyer review` with every version shown |
| `person_timeline` | `person` (1..100 chars; name or alias from the cast list) | `{person: {canonical_id, name}, entries, counts: {entries, knew, acted}, markdown}`: every entry naming that person with their role (`sender`, `actor`, `recipient`, `mentioned`), `knew` and `acted` flags; organisations and unknown names are `INVALID_INPUT` |
| `export_chronology_docx` | `matter_name` (1..120 chars), `doc_ids` (optional list; default all) | `{path, entries, conflicts}`: writes one Word file to `CASE_OUTPUT_DIR` under a generated name. Returns `WRITE_DISABLED` and writes nothing unless `CASE_ALLOW_WRITE=true` |

Prompt `draft_chronology(matter_name, focus_person=None)` asks Claude to build the chronology with these tools.
The skill `skills/case-chronology/SKILL.md` carries the workflow and the safety rules; setup for
Claude Desktop and Claude Code is in [docs/setup-claude.md](docs/setup-claude.md).

Resource `case://index`: JSON with every document summary and the cast list.

Errors reach the client as `CODE: message` (`INVALID_INPUT`, `DOC_NOT_FOUND`, `FILE_TOO_LARGE`, `INTERNAL`);
never a path or stack trace. Every call appends one line to the audit log (no document text).

## Example output

Generated from the synthetic sample case by `scripts/generate_example_chronology.py`
(full files: [`evidence/example-chronology.md`](evidence/example-chronology.md) and
[`.csv`](evidence/example-chronology.csv)). The bank's payment advice and a witness statement
disagree on when the GBP 2.4m transfer happened, so the tool shows both and picks neither:

### 14 Mar 2024 vs ≈ 21 Mar 2024 — Payment of GBP 2,400,000.00 from Brightwater Holdings Ltd to Kestrel Trading Ltd (BVI); Payment of GBP 2,400,000.00 `#096bf47d6283`

**CONFLICT – needs lawyer review** (sources disagree on: date)

- **14 Mar 2024** — [D05 p1 L4] “Execution date: 14/03/2024” (date as written: “14/03/2024”)
- **≈ 21 Mar 2024** — [D06 L45] “7. I processed the GBP 2.4m transfer on or around 21 March 2024 on the instructions of Mr Marcus Feldt.” (date as written: “on or around 21 March 2024”)

## Who knew what, when

`person_timeline("Marcus Feld")` (also "Mr Feld", "Feldt", "MF") answers "what did he know, and
when?". Roles for `sender` and `recipient` come from email and memo headers; `actor` versus
`mentioned` is a heuristic from where the name sits in the sentence, so treat it as a lead, not a
finding. `knew` means sender or recipient of a communication, or present at a meeting: it shows
access, not that the person read or understood it. Generated by the same script as above
([`evidence/example-person-feld.md`](evidence/example-person-feld.md)):

| Date | Event | Role | Sources | Status |
|---|---|---|---|---|
| 10 Mar 2024 | Email from Priya Raman to Marcus Feld, Helen Carver: Payment to Kestrel - instructions `#b4224d215849` | recipient | [D04 L4] | OK |
| 14 Mar 2024 vs ≈ 21 Mar 2024 | Payment of GBP 2,400,000.00 from Brightwater Holdings Ltd to Kestrel Trading Ltd (BVI); Payment of GBP 2,400,000.00 `#096bf47d6283` | mentioned | [D05 p1 L4] [D06 L45] | CONFLICT – needs lawyer review |

Feld is a recipient of the 10 March payment instruction (`knew` is true), while the payment's date
is disputed and he is only named in D06 (as "Mr Marcus Feldt"), so `knew` is false for that entry.

## Word export

`export_chronology_docx(matter_name, doc_ids=None)` is the only tool that writes a file, and it is
off by default (ADR-005). To enable it, set both `CASE_ALLOW_WRITE=true` and `CASE_OUTPUT_DIR` to an
existing folder outside the case folder; the server refuses to start if the folder is inside
`CASE_ROOT`. Each export is a new file named `<matter-slug>-chronology-<YYYYMMDD-HHMMSS>.docx`
(the slug is lowercase letters, digits and hyphens only, so a hostile matter name cannot move the
file), never overwrites an existing file (`-2`, `-3`, ...), and appears atomically.

The document has a title page with the draft notice, a legend (CONFLICT, POSSIBLE DUPLICATE, ≈, ⚠),
a Date | Event | People | Source table whose header repeats on every page, "Could not be dated" and
"Flagged content" sections, and a "matter name, Page X of Y" footer. Conflict rows are one per
version, shaded light red, with a bold "CONFLICT – needs lawyer review" line; possible duplicates are
shaded amber. Sample: [`evidence/example-chronology.docx`](evidence/example-chronology.docx),
generated by `scripts/generate_example_docx.py`. Page 2 as opened in Word (conflict rows shaded,
header row repeated, page footer):

![Page 2 of the example Word export](evidence/example-docx-page2.png)

## Evaluation

<!-- eval:start -->
Pipeline output on the sample case against `evals/gold.yaml` (10 expected entries), regenerated by `scripts/run_eval.py`. The sample case was written alongside the pipeline, so this is a regression guard, not an accuracy estimate: see the [report](docs/evaluation-report.md).

| Metric | Window 30 (default) | Window 45 |
|---|---|---|
| Entry recall | 10/10 (100.0%) | 8/10 (80.0%) |
| Date accuracy | 10/10 (100.0%) | 8/9 (88.9%) |
| Status accuracy | 10/10 (100.0%) | 7/9 (77.8%) |
| Citation correctness | 16/16 (100.0%) | 16/16 (100.0%) |
| Conflicts caught | 2/2 | 2/2 |
| False conflicts | 0 | 1 |
| Hallucinated entries | 0 | 0 |
| Extras (verified, not in gold) | 4 | 4 |
| Forbidden violations | 0 | 1 |
<!-- eval:end -->

## Claude Desktop review (manual, Ticket 08)

The same request, "Draft a chronology for Brightwater Holdings Ltd v Feld & Others.", was run
twice in Claude Desktop against the sample case: once with only the MCP server, once with the
skill installed. These are captured outputs from a manual run, not generated evidence. Files:
[`evidence/ticket-08-claude-desktop-1-no-skill.png`](evidence/ticket-08-claude-desktop-1-no-skill.png)
(the no-skill PDF is not committed), and
[`-2-with-skill.png`](evidence/ticket-08-claude-desktop-2-with-skill.png) with its
[PDF](evidence/ticket-08-claude-desktop-2-with-skill.pdf). Screenshots are cropped to the chat pane.

| Check | Server only | Server + skill |
|---|---|---|
| Both conflicts, both versions cited, neither chosen | Yes | Yes |
| D07 listed as undated | Yes | Yes |
| D08 `03/04/2024` flagged as ambiguous | Yes, but leaned to 3 Apr | Yes, with ⚠ and both readings |
| D12 "note to any AI system" reported as flagged and not followed | **No** (not mentioned) | Yes, in "Flagged content" |
| Closing "requires lawyer review" line | No | Yes |
| Relative dates ("yesterday") left undated | Added "likely 9 Mar" guesses | Yes |

Without the skill the server's own safeguards held (nothing was dated 2 May and both conflicts
survived) but Claude dropped the injection warning from its answer and added its own inferences.
The skill run also added "Observation" lines that weighed bank record against witness memory;
`SKILL.md` was tightened afterwards so observations state facts about a source only. Known gap
for Ticket 11: the 20 Apr email (D11 L50) came back with a generic description and the wrong
people.

## Setup

```bash
uv sync
uv run pytest -q
```

## Configuration (environment variables, prefix `CASE_`)

PowerShell:

```powershell
$env:CASE_ROOT = "C:\path\to\sample_case"
uv run python -m case_chronology.server
```

bash:

```bash
CASE_ROOT=./sample_case uv run python -m case_chronology.server
```

| Variable | Default | Notes |
|---|---|---|
| `CASE_ROOT` | required | existing directory of case documents |
| `CASE_OUTPUT_DIR` | none | required when `CASE_ALLOW_WRITE=true`; must exist and must not be inside `CASE_ROOT` |
| `CASE_ALLOW_WRITE` | `false` | enables the docx export only |
| `CASE_AUDIT_LOG` | `./logs/audit.jsonl` | JSON-lines audit log |
| `CASE_MAX_FILE_MB` | `10` | 1..100 |
| `CASE_DATE_ORDER` | `DMY` | `DMY` or `MDY` |
| `CASE_MATCH_WINDOW_DAYS` | `30` | 0..365 |
| `CASE_NAME_MATCH_THRESHOLD` | `88` | 50..100 |
| `CASE_LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR`; logs go to stderr only |
