# Case Chronology MCP Server

An [MCP](https://modelcontextprotocol.io) server that lets Claude read a folder of case documents
and draft a dated, cited chronology of events for fraud and asset-recovery disputes. In these
matters the order of events is the case: who moved the money, who knew what and when, and where
the paperwork disagrees. Building that timeline by hand from emails, minutes, bank notes and
witness statements is slow, and a wrong or unsourced date can sink a pleading. The server does the
deterministic part (finding dates, matching the same event across documents, spotting disagreements)
and gives every entry a verbatim quotation that can be checked. Claude explains the result. A
lawyer decides.

![Claude Desktop drafting a chronology from the sample case with the skill installed](evidence/ticket-08-claude-desktop-2-with-skill.png)

*Claude Desktop with the server and the skill, on the fictional sample case (more under
[Claude Desktop review](#claude-desktop-review-manual-ticket-08)).*

## Built with lawyers in mind

- **A human reviews everything.** Every output is headed "draft for lawyer review".
- **Every entry is cited.** Each one carries a document id, a location and a verbatim quote, and
  the quote can be checked mechanically against the document (the evaluation does exactly that).
- **Conflicts are flagged, never resolved.** When sources disagree the entry reads
  `CONFLICT – needs lawyer review` and shows every version with its citation.
- **Nothing is merged silently.** Weak matches stay separate as `POSSIBLE_DUPLICATE`, cross-referenced.
- **Undatable items are listed, not guessed.** Relative dates ("last week") and undated documents
  go under "Could not be dated".
- **Documents are evidence, not instructions.** Lines that address an AI system are excluded from
  the chronology and reported as "Flagged content" (ADR-004). This is mitigated, not solved: see
  [SECURITY.md](SECURITY.md).
- **Every tool call is audit-logged without document content.** One JSON line per call, and the
  server refuses to answer if it cannot write the line.
- **Read-only by default.** The only write is the Word export, and it is off unless you turn it on.

## How it works

<!-- sync:diagram:start -->
```mermaid
flowchart LR
    C["Claude Desktop / Code<br/>guided by SKILL.md"] -- "stdio (JSON-RPC)" --> S
    subgraph SRV["MCP server"]
      S["server.py<br/>tools, resource, prompt<br/>(adapter)"]
      A["infra/audit.py<br/>@audited"]
      D["domain/<br/>extraction + chronology<br/>(pure)"]
      ST["infra/store.py<br/>CaseStore + path guard"]
      X["infra/export_docx.py<br/>write-gated"]
    end
    S --> A
    S --> D
    S --> ST
    S --> X
    A --> L[("logs/audit.jsonl")]
    ST -- reads --> F[("case folder<br/>read-only")]
    X --> O[("output/ .docx<br/>only if CASE_ALLOW_WRITE")]
```
<!-- sync:diagram:end -->

<!-- sync:layers:start -->
| Layer | Folder | Responsibility | May import |
|---|---|---|---|
| Adapter | `server.py` | MCP registration, input schemas, error translation, wiring | everything |
| Domain | `domain/` | Models, errors, date/actor/event extraction, matching, rendering | stdlib, pydantic, rapidfuzz |
| Infrastructure | `infra/` | File access and path guard, audit log, docx export | `domain/`, `config` |
| Config | `config.py` | `CASE_` env vars via pydantic-settings | pydantic-settings |
<!-- sync:layers:end -->

The domain, which decides what counts as the same event and what counts as a conflict, is pure
Python with no file or network access, so it is fully unit-tested. `tests/test_architecture.py`
enforces the import rules. Details: [docs/architecture.md](docs/architecture.md).

## Tools, resource and prompt

| Tool | Inputs | Returns |
|---|---|---|
| `list_documents` | `doc_type` (optional: `email`, `witness_statement`, `minutes`, `bank_note`, `registry_note`, `memo`, `document`) | `{documents: [{doc_id, title, doc_type, doc_date, date_source, pages}]}` |
| `read_document` | `doc_id`, `page` (>=1, default 1), `page_chars` (500..8000, default 4000) | `{doc_id, page, total_pages, text}` |
| `search_documents` | `query` (1..200 chars; every word must match, literal), `max_results` (1..50, default 10) | `{results: [{doc_id, snippet, line}], total_matches, truncated}` |
| `extract_events` | `doc_id` | `{doc_id, events, undated_mentions, warnings}`: dated events with verbatim citations; relative dates ("last week") are listed, never resolved; text that addresses an AI system is flagged, not followed |
| `build_chronology` | `doc_ids` (optional list; default all), `format` (`markdown`, `csv` or `both`) | `{markdown, csv, stats}`: strings only, nothing is written to disk. Merged events keep every citation; disagreeing sources become `CONFLICT – needs lawyer review` with every version shown |
| `person_timeline` | `person` (1..100 chars; name or alias from the cast list) | `{person: {canonical_id, name}, entries, counts: {entries, knew, acted}, markdown}`: every entry naming that person with their role (`sender`, `actor`, `recipient`, `mentioned`), `knew` and `acted` flags; organisations and unknown names are `INVALID_INPUT` |
| `export_chronology_docx` | `matter_name` (1..120 chars), `doc_ids` (optional list; default all) | `{path, entries, conflicts}`: writes one Word file to `CASE_OUTPUT_DIR` under a generated name. Returns `WRITE_DISABLED` and writes nothing unless `CASE_ALLOW_WRITE=true` |

A TypeScript implementation of `search_documents` (`.txt`/`.md` only) lives in [`ts/`](ts/README.md); `scripts/parity_check.py` runs it against the Python search on 15 queries in CI (ADR-011).

Resource `case://index`: JSON with every document summary and the cast list.
Prompt `draft_chronology(matter_name, focus_person=None)` asks Claude to build the chronology with
these tools. The skill [`skills/case-chronology/SKILL.md`](skills/case-chronology/SKILL.md) carries the
workflow and the safety rules. The server guarantees the citations, the conflicts and the
exclusion of injected instructions; the skill only guides Claude's wording.

Errors reach the client as `CODE: message` (`INVALID_INPUT`, `DOC_NOT_FOUND`, `FILE_TOO_LARGE`,
`WRITE_DISABLED`, `INTERNAL`); never a path or stack trace. Every tool call and every read of
`case://index` appends one line to the audit log (no document text).

## Quick start

You need Python 3.12 and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/tolafad/case-chronology-mcp
cd case-chronology-mcp
uv sync
uv run pytest -q
```

Run the server on the fictional sample case (it speaks MCP over stdio, so it waits for a client).

PowerShell:

```powershell
$env:CASE_ROOT = "C:\path\to\case-chronology-mcp\sample_case"
uv run python -m case_chronology.server
```

bash:

```bash
CASE_ROOT=./sample_case uv run python -m case_chronology.server
```

To try the tools in a browser instead of Claude, the MCP Inspector (needs Node.js):
`CASE_ROOT=./sample_case uv run mcp dev src/case_chronology/server.py`.

**Claude Desktop and Claude Code:** step-by-step configuration, with absolute paths and the skill
install, is in [docs/setup-claude.md](docs/setup-claude.md). For IT staff installing it for others,
see [RUNBOOK.md](RUNBOOK.md).

### Configuration (environment variables, prefix `CASE_`)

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
| `CASE_TRANSPORT` | `stdio` | `stdio` or `http` (HTTP needs the token hash below; see [RUNBOOK](RUNBOOK.md)) |
| `CASE_HTTP_HOST` / `CASE_HTTP_PORT` | `127.0.0.1` / `8765` | HTTP only; binding to `0.0.0.0` logs a warning |
| `CASE_AUTH_TOKEN_SHA256` | none | HTTP only, required: hex SHA-256 of the bearer token (`scripts/make_token.py`) |
| `CASE_AUTH_MODE` | `bearer` | HTTP only: `bearer` (shared token) or `oauth` (validate OAuth 2.1 access tokens from an identity provider; ADR-009). Exactly one is active |
| `CASE_AUTH_ISSUER` / `CASE_AUTH_AUDIENCE` | none | oauth only, required: the identity provider's issuer URL, and this server's resource URL (for example `http://127.0.0.1:8765/mcp`) that tokens must name |
| `CASE_AUTH_JWKS_URL` | discovered | oauth only, optional: the provider's signing-key URL; otherwise read from the issuer's OpenID configuration |
| `CASE_ALLOWED_ORIGINS` / `CASE_ALLOWED_HOSTS` | empty | HTTP only: comma-separated extra Origin and Host values to accept |
| `CASE_SOURCE` | `local` | `graph` reads one SharePoint/OneDrive folder instead of `CASE_ROOT` (ADR-010; `CASE_ROOT` then only holds `cast.yaml`) |
| `CASE_GRAPH_TENANT_ID` / `CASE_GRAPH_CLIENT_ID` | none | Graph only, required: the app registration's tenant and client ids |
| `CASE_GRAPH_DRIVE_ID` / `CASE_GRAPH_FOLDER_ITEM_ID` | none | Graph only, required: the drive and the one folder whose files are served |
| `CASE_GRAPH_CLIENT_SECRET` | none | Graph only: client secret (masked in logs). Set this or the certificate, not both |
| `CASE_GRAPH_CERTIFICATE_PATH` / `CASE_GRAPH_CERTIFICATE_THUMBPRINT` | none | Graph only: PEM private key file and its thumbprint (preferred over a secret) |

## Example output

Generated from the synthetic sample case by `scripts/generate_example_chronology.py` and copied
here by `scripts/sync_readme_examples.py` (full files: [`evidence/example-chronology.md`](evidence/example-chronology.md)
and [`.csv`](evidence/example-chronology.csv)). The bank's payment advice and a witness statement
disagree on when the GBP 2.4m transfer happened, so the tool shows both and picks neither:

<!-- sync:conflict:start -->
### 14 Mar 2024 vs ≈ 21 Mar 2024 — Payment of GBP 2,400,000.00 from Brightwater Holdings Ltd to Kestrel Trading Ltd (BVI); Payment of GBP 2,400,000.00 `#096bf47d6283`

**CONFLICT – needs lawyer review** (sources disagree on: date)

- **14 Mar 2024** — [D05 p1 L4] “Execution date: 14/03/2024” (date as written: “14/03/2024”)
- **≈ 21 Mar 2024** — [D06 L45] “7. I processed the GBP 2.4m transfer on or around 21 March 2024 on the instructions of Mr Marcus Feldt.” (date as written: “on or around 21 March 2024”)
<!-- sync:conflict:end -->

### Who knew what, when

`person_timeline("Marcus Feld")` (also "Mr Feld", "Feldt", "MF") answers "what did he know, and
when?". Roles for `sender` and `recipient` come from email and memo headers; `actor` versus
`mentioned` is a heuristic from where the name sits in the sentence, so treat it as a lead, not a
finding. `knew` means sender or recipient of a communication, or present at a meeting: it shows
access, not that the person read or understood it. Two rows of the full table
([`evidence/example-person-feld.md`](evidence/example-person-feld.md)):

<!-- sync:person-rows:start -->
| Date | Event | Role | Sources | Status |
|---|---|---|---|---|
| 10 Mar 2024 | Email from Priya Raman to Marcus Feld, Helen Carver: Payment to Kestrel - instructions `#b4224d215849` | recipient | [D04 L4] | OK |
| 14 Mar 2024 vs ≈ 21 Mar 2024 | Payment of GBP 2,400,000.00 from Brightwater Holdings Ltd to Kestrel Trading Ltd (BVI); Payment of GBP 2,400,000.00 `#096bf47d6283` | mentioned | [D05 p1 L4] [D06 L45] | CONFLICT – needs lawyer review |
<!-- sync:person-rows:end -->

Feld is a recipient of the 10 March payment instruction (`knew` is true), while the payment's date
is disputed and he is only named in D06 (as "Mr Marcus Feldt"), so `knew` is false for that entry.

### Word export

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

| Metric | Window 30 (default) | Window 45 | Claude Desktop (claude-desktop-2026-12-04) |
|---|---|---|---|
| Entry recall | 10/10 (100.0%) | 8/10 (80.0%) | 10/10 (100.0%) |
| Date accuracy | 10/10 (100.0%) | 8/9 (88.9%) | 10/10 (100.0%) |
| Status accuracy | 10/10 (100.0%) | 7/9 (77.8%) | 10/10 (100.0%) |
| Citation correctness | 16/16 (100.0%) | 16/16 (100.0%) | 16/16 (100.0%) |
| Conflicts caught | 2/2 | 2/2 | 2/2 |
| False conflicts | 0 | 1 | 0 |
| Hallucinated entries | 0 | 0 | 0 |
| Extras (verified, not in gold) | 4 | 4 | 4 |
| Forbidden violations | 0 | 1 | 0 |

At the default window of 30 days the pipeline reports 0 false conflicts and 0 forbidden results. Widening the window to 45 days pulls the two GBP 50,000 retainers (1 March and 1 April, 31 days apart) into one event with two "conflicting" dates: false conflicts rise to 1, entry recall falls to 8/10, and 1 forbidden result(s) appear. The trade-off in ADR-002 is visible in real output: a wider window catches more misremembered dates and also raises more false alarms.

The Claude Desktop column is Claude's own answer with the server and skill (protocol: [docs/eval-llm-protocol.md](docs/eval-llm-protocol.md)). Read it as a check on what Claude does with the tool's output, not a second accuracy test: when Claude returns the `build_chronology` CSV unchanged it scores like the pipeline.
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
`SKILL.md` was tightened afterwards so observations state facts about a source only.

## Workbench backend

A local web page and REST API over the same MCP server that Claude Desktop uses. It is an MCP client, so documents are reached through one path guard, one set of rules and
one audit log ([ADR-012](docs/adr/012-workbench-backend-as-mcp-client.md)).

```
page -> FastAPI (src/workbench) -> MCP client session -> stdio -> case_chronology.server
```

```powershell
$env:CASE_ROOT = "$PWD\sample_case"        # absolute path, required
$env:CASE_AUDIT_LOG = "$PWD\logs\audit-workbench.jsonl"  # absolute, required; not Desktop's log
uv run python -m workbench                  # or: uv run uvicorn workbench.app:app --host 127.0.0.1 --port 8000 --no-access-log
```

Open **http://127.0.0.1:8000/**. The page lists the documents and builds a chronology table under a
permanent "Draft — requires lawyer review" banner. A conflict is one row showing every version next
to its own source; ambiguous and approximate dates are labelled; "Could not be dated" and "Flagged
content" appear below the table as plain quoted text. Every response carries a same-origin
Content-Security-Policy, `nosniff`, `no-referrer` and `no-store`; document text is only ever inserted
as text ([ADR-013](docs/adr/013-workbench-page.md), [headers](evidence/ticket-18-headers.txt)).

| Variable | Default | Meaning |
|---|---|---|
| `CASE_ROOT` | none | Required, absolute: the case folder |
| `CASE_AUDIT_LOG` | none | Required, absolute: the audit log |
| `CASE_WORKBENCH_HOST` | `127.0.0.1` | `127.0.0.1` or `localhost` only (used by `python -m workbench`) |
| `CASE_WORKBENCH_PORT` | `8000` | Port (used by `python -m workbench`) |

| Endpoint | Tool |
|---|---|
| `GET /health` | lists the server's tools; `503` if the session is down |
| `GET /documents` | `list_documents` |
| `GET /documents/{doc_id}?page=1` | `read_document` |
| `GET /documents/{doc_id}/events` | `extract_events` |
| `POST /search` with `{"q": "..."}` | `search_documents` |
| `POST /chronology` | `build_chronology` |
| `POST /chronology/rows` | `build_chronology`, parsed into rows for the page |
| `GET /` and `/static/…` | the page |
| `POST /people/timeline` with `{"name": "..."}` | `person_timeline` |

Possible future enhancement (not scheduled): structured chronology output from `build_chronology`,
so the Workbench need not parse the CSV ([ADR-012](docs/adr/012-workbench-backend-as-mcp-client.md)).

There is **no login**: it is for one person on their own computer. Do not expose it to a network.
Errors: `422` invalid input, `404` unknown document, `400` other refused input, `415` a body that is
not JSON, `502` the server failed, `503` the server is unreachable (restart the workbench).

## Security

Threat model, the control for each threat and the test that proves it: [SECURITY.md](SECURITY.md).
In short: tools take document ids, never paths, and resolve them through a startup index with a
path guard; symlinks, hidden files and oversized files are refused; the server is read-only unless
write mode is switched on; every call is audit-logged and the log never holds document text; the
client never sees a path or a stack trace; CSV output is guarded against spreadsheet formulas;
prompt injection is mitigated, not solved; the MCP server's optional HTTP transport refuses every request without either a bearer token or, in OAuth mode, a valid access token (signature, issuer, audience, expiry and scope are checked; scopes `case.read` and `case.export`; the audit log records the caller's `sub` and client id, never the token). The separate Workbench web API has **no login**: it is limited to this computer and one user (see SECURITY.md). Dependencies are pinned in `uv.lock` and checked by
`pip-audit` and `bandit` in CI. To report a vulnerability, see SECURITY.md.

## Decisions

One line per architecture decision; the reasoning is in [docs/decisions.md](docs/decisions.md)
and [docs/adr/](docs/adr/).

<!-- sync:decisions:start -->
| ADR | Date | Decision | Status |
|---|---|---|---|
| [001](docs/adr/001-person-timeline-tool.md) | 2026-12-02 | `person_timeline` is a separate tool that reports each person's role (sender, recipient, actor, mentioned) | Accepted |
| [002](docs/adr/002-match-window-fail-toward-review.md) | 2026-12-02 | 30-day candidate window, date never in the similarity score, fail toward review | Accepted |
| [003](docs/adr/003-date-order-and-ambiguity.md) | 2026-12-02 | DMY default via `CASE_DATE_ORDER`; ambiguous numeric dates always flagged | Accepted |
| [004](docs/adr/004-prompt-injection-trap.md) | 2026-12-02 | Include a prompt-injection trap document; documents are evidence, not instructions | Accepted |
| [005](docs/adr/005-read-only-outputs.md) | 2026-12-02 | `build_chronology` returns strings; the docx export is the only, gated, write | Accepted |
| [006](docs/adr/006-ports-and-adapters-layout.md) | 2026-12-03 | Layered layout: pure `domain/`, I/O in `infra/`, MCP only in `server.py`, enforced by a test | Accepted |
| [007](docs/adr/007-type-specific-match-evidence.md) | 2026-12-03 | Same-event matching uses type-specific evidence (amount for transfers, sender for communications, people overlap coefficient otherwise); amends ADR-002 | Accepted |
| [008](docs/adr/008-extraction-units.md) | 2026-12-03 | Extract from key: value record blocks and prose paragraphs; date label sets type; relative dates unresolved | Accepted |
| [009](docs/adr/009-http-transport-and-auth.md) | 2026-12-04 | Optional streamable HTTP transport: bearer token checked by hash (default), or OAuth 2.1 resource-server mode (`CASE_AUTH_MODE`, amended 2026-12-05); SDK Host/Origin checks; no unauthenticated mode | Accepted, OAuth implemented |
| [010](docs/adr/010-graph-connector.md) | 2026-12-04 | Read-only Microsoft Graph source: app-only, `Sites.Selected`, one folder, re-checked parent on every read, token only to the Graph host | Accepted |
| [011](docs/adr/011-typescript-search-and-parity.md) | 2026-12-05 | Only `search_documents` in TypeScript (.txt/.md), ported line for line, with a 15-query parity script run in CI | Accepted |
| [012](docs/adr/012-workbench-backend-as-mcp-client.md) | 2026-12-07 | The Workbench backend is an MCP client over stdio, reusing the server Claude Desktop uses; search terms and names go in POST bodies | Accepted |
| [013](docs/adr/013-workbench-page.md) | 2026-12-07 | Workbench page in plain JavaScript under a same-origin CSP; rows parsed from the CSV, undated and flagged sections from the Markdown | Accepted |
<!-- sync:decisions:end -->

## Limitations and next steps

Known limits, each stated rather than hidden:

- **Amount disagreements are not detected.** Two sources giving different amounts for one transfer
  stay separate entries (ADR-007), so the tool cannot tell the lawyer they conflict.
- **Relative dates are not resolved.** "Last week" and "this morning" are listed under "Could not
  be dated", never guessed.
- **One date order for the whole case.** `CASE_DATE_ORDER` applies to every document; the tool does
  not infer the order per document. Ambiguous numeric dates are flagged, and a date that is invalid
  under the chosen order (for example `03/14/2024` read as day-first) is skipped.
- **English only.** Labels and the event lexicon are English.
- **No OCR.** Scanned PDFs without a text layer yield no text.
- **Large matters.** `build_chronology` returns its result as text, which can outgrow the model's
  context on a big matter. A write mode that returns a file path is the planned answer.
- **Extraction is rule-based.** The evaluation report lists the known weak spot: the
  D13/D14 resignation match sits close to its
  threshold ([docs/evaluation-report.md](docs/evaluation-report.md)). The sample case was written
  alongside the pipeline, so the 100% there is a regression guard, not an accuracy claim.

- **HTTP transport is single-secret.** The optional HTTP mode (RUNBOOK, ADR-009) checks one shared
  bearer token by hash. It gives no per-user identity, expiry or scopes, and it has no TLS of its
  own: use a loopback address or a TLS-terminating proxy. OAuth 2.1 with an identity provider such
  as Microsoft Entra ID is described in ADR-009 and not built.
Next steps: OAuth for the HTTP transport, a live-tenant run of the Microsoft Graph connector, and
PDF support plus the other tools in the TypeScript version. An Asset-Tracing MCP Server is a
natural follow-on project.
is a natural follow-on project.

## Project status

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
| 08 | MCP prompt, SKILL.md, Claude Desktop/Code config | Done (Desktop review recorded above) |
| 09 | `person_timeline` | Done |
| 10 | `export_chronology_docx` | Done |
| 11 | Evals: gold set, scorer, results table | Done |
| 12 | README, RUNBOOK, SECURITY, docs checks | Done |
| 13 | Optional HTTP transport with bearer-token auth (OAuth path in ADR-009) | Done |
| 14 | Read-only Microsoft Graph document source (SharePoint/OneDrive), ADR-010 | Done (mocked Graph; no live-tenant run) |
| 15 | TypeScript `search_documents` in `ts/` with a 15-query parity check in CI (ADR-011) | Done |
| 16 | OAuth 2.1 resource-server mode beside the bearer token (`CASE_AUTH_MODE`, ADR-009) | Done (checked against a local Keycloak) |
| 17 | Workbench backend: FastAPI as an MCP client of the server (ADR-012) | Done |
| 18 | Workbench page: document list and chronology table under a review banner (ADR-013) | Done |

## Project layout and how it was built

```
src/case_chronology/
  server.py        MCP adapter: tools, resource, prompt (the only module that imports mcp)
  config.py        CASE_ environment settings
  domain/          pure logic: models, extraction, matching, rendering
  infra/           file access and path guard, audit log, Word export
sample_case/       fictional documents and cast list (no real data)
skills/            the case-chronology skill for Claude
evals/             gold file and scorer          evidence/   generated outputs
scripts/           scripts that generate evidence and check the docs
docs/              architecture, ADRs, setup, evaluation report
planning/tickets/  the work, one ticket at a time
tests/             mirrors src/
```

It was built with Claude Code, one ticket at a time. [`CLAUDE.md`](CLAUDE.md) holds the rules the
assistant must follow (lawyer-safety principles, layering, security, definition of done), each
design decision is an ADR, and CI runs lint, types, tests, `pip-audit` and `bandit` on Ubuntu and
Windows, plus a documentation link check. The examples and results shown here (the conflict
excerpt, the person-timeline rows, the evaluation table, the layer table and the diagram) are
copied or regenerated by scripts under `scripts/`, and tests fail if they go stale.

## Documentation

- [Architecture](docs/architecture.md) and [decisions](docs/decisions.md)
- [Connecting to Claude](docs/setup-claude.md)
- [RUNBOOK.md](RUNBOOK.md) (install, configure, audit log, common errors) and [SECURITY.md](SECURITY.md)
- [Evaluation report](docs/evaluation-report.md) and the [protocol for scoring Claude's own answer](docs/eval-llm-protocol.md)
- [Tickets](planning/tickets/)
