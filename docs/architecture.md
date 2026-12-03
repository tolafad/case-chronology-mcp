# Architecture

The server parses case documents deterministically and proposes a chronology. Claude reasons over it
and explains conflicts. A lawyer decides. Tools take document ids, never file paths, and every call is
audit-logged.

## Components

```mermaid
flowchart LR
    C["Claude Desktop / Code<br/>guided by SKILL.md"] -- "stdio (JSON-RPC)" --> S
    subgraph MCP server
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

| Layer | Folder | Responsibility | May import |
|---|---|---|---|
| Adapter | `server.py` | MCP registration, input schemas, error translation, wiring | everything |
| Domain | `domain/` | Models, errors, date/actor/event extraction, matching, rendering | stdlib, pydantic, rapidfuzz |
| Infrastructure | `infra/` | File access and path guard, audit log, docx export | `domain/`, `config` |
| Config | `config.py` | `CASE_` env vars via pydantic-settings | pydantic-settings |

Why ports and adapters: the domain (the part that decides what a conflict is) is pure and fully
unit-testable, and new transports (HTTP + auth) or stores (SharePoint via Microsoft Graph) are new
adapters that leave the matcher untouched. `tests/test_architecture.py` enforces the import rules.

Java/Spring analogy: `server.py` ≈ `@RestController`, `domain/` ≈ service + entities with no Spring
annotations, `infra/` ≈ repositories and clients, `config.py` ≈ `@ConfigurationProperties`.

## Tools

| Tool | Inputs | Output |
|---|---|---|
| `list_documents` | `doc_type: str \| None` | `[{doc_id, title, doc_type, doc_date, date_source, pages}]` |
| `read_document` | `doc_id`, `page=1`, `page_chars=4000` | `{doc_id, page, total_pages, text}` |
| `search_documents` | `query` (1..200), `max_results=10` | `[{doc_id, snippet, line}]` |
| `extract_events` | `doc_id` | `{events, undated_mentions, warnings}` |
| `build_chronology` | `doc_ids \| None`, `format` | `{markdown, csv, stats}` (strings only) |
| `person_timeline` | `person` | entries with the person's role |
| `export_chronology_docx` | `matter_name`, `doc_ids` | `{path}`, write-gated |

Resource: `case://index` (documents + cast list). Prompt: `draft_chronology(matter_name, focus_person)`.

## Data model

```python
class SourceRef(BaseModel):
    doc_id: str
    location: str            # "L42" for txt/md, "p2" for PDF
    quote: str               # verbatim, <= 300 chars, mechanically checkable

class EventDate(BaseModel):
    value: date | None
    precision: Literal["day", "month", "year", "unknown"]
    raw: str
    ambiguous: bool
    resolved_from: Literal["explicit", "doc_header", "none"]

class Actor(BaseModel):
    canonical_id: str | None
    raw: str
    role: Literal["sender", "recipient", "actor", "mentioned"]

class Event(BaseModel):
    event_id: str            # sha1(doc_id + location)
    date: EventDate
    actors: list[Actor]
    event_type: Literal["TRANSFER", "MEETING", "AGREEMENT", "COMMUNICATION",
                        "CORPORATE_CHANGE", "OTHER"]
    amount: Money | None     # int minor units + ISO currency
    description: str
    source: SourceRef

class ChronologyEntry(BaseModel):
    entry_id: str
    status: Literal["OK", "MERGED", "CONFLICT", "POSSIBLE_DUPLICATE", "UNDATED"]
    sort_date: date | None
    versions: list[Event]    # >= 1, each keeps its citation
    conflict_fields: list[str]
    related_entry_ids: list[str]
    notes: list[str]
```

## Extraction (deterministic)

Sentences containing a date expression become candidate events. Names are matched to `cast.yaml`
aliases with rapidfuzz (threshold 88, catches "Feldt" for "Feld"). Event type comes from a keyword
lexicon. Email From/To/Cc headers give sender and recipient roles. In free text, actor vs mentioned is
a heuristic (grammatical subject near the verb) and is documented as such.

## Same-event matching and conflict detection

1. **Normalise:** canonical actor ids, event type, amount in minor units.
2. **Candidate pairs:** different documents, dates within `CASE_MATCH_WINDOW_DAYS` (30), or either date
   unknown. The date is never part of the similarity score: a conflict *is* one event with two dates.
3. **Score:** same event type (gate); actor Jaccard >= 0.5; equal amounts when both present; description
   `token_set_ratio` >= 60 or matched amount. Type + actors pass with weak other evidence = possible match.
4. **Cluster:** union-find; clusters over 4 events flagged, not trusted.
5. **Classify:**

| Situation | Status |
|---|---|
| All dates equal | `MERGED`, all citations kept |
| Compatible precision (14 Mar vs March) | `MERGED`, more precise date + note |
| Dates or amounts differ | `CONFLICT – needs lawyer review` |
| Possible match only | `POSSIBLE_DUPLICATE`, cross-referenced |
| No date | "Could not be dated" |

Output is deterministic. Claude explains CONFLICT and POSSIBLE_DUPLICATE entries; it does not change them.

## Security

| Control | How |
|---|---|
| Path traversal | doc_id regex; startup index; `resolve().is_relative_to(CASE_ROOT)`; no symlinks, hidden or oversized files |
| Least privilege | Read-only by default; one gated write (docx) to `CASE_OUTPUT_DIR` |
| Audit | `@audited` JSON lines; never document text; append-only |
| Input validation | Pydantic constraints on every tool input |
| Error hygiene | Typed codes to client; traces and paths only on stderr |
| Prompt injection | Documents are evidence, not instructions (SKILL.md); mitigated, not solved |
| Supply chain | `uv.lock`, `pip-audit`, `bandit` in CI |
| Protocol | Nothing on stdout except MCP |

## Evaluation

`evals/gold.yaml` (about 8 expected entries) and `evals/score.py`, which scores any chronology CSV.
Metrics: entry recall, date accuracy, citation correctness (quote found in cited doc and contains the
date text), conflicts caught and false conflicts, hallucinated entries, extras. Results are regenerated
into `evidence/` and shown in `docs/evaluation-report.md`.

## Sample case

Fictional matter *Brightwater Holdings Ltd v Feld & Others*; traps listed in `evals/TRAPS.md`.
