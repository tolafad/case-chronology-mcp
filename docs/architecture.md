# Architecture

The server parses case documents deterministically and proposes a chronology. Claude reasons over it
and explains conflicts. A lawyer decides. Tools take document ids, never file paths, and every call is
audit-logged.

## Components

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
| `export_chronology_docx` | `matter_name`, `doc_ids` | `{path, entries, conflicts}`, write-gated |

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

## Extraction (deterministic, ADR-008)

Text is normalised first (markdown emphasis removed); quotes and citation checks use the normalised text.
Each document is split into **blocks**:

- **Record blocks:** runs of `Label: value` lines (email and memo headers, bank payment notes, registry
  notes). The date's label sets the event type: `Date of meeting` → MEETING; `Execution date`,
  `Payment date`, `Value date` → TRANSFER; email/memo `Date`, `Received`, `Filed` → COMMUNICATION;
  anything else → OTHER. The amount comes from an `Amount` line. Email From/To/Cc give sender and
  recipient roles; an email with no `Date` produces an UNDATED communication.
- **Prose paragraphs:** each explicit date creates a candidate event; the type comes from a keyword
  lexicon with fixed priority (CORPORATE_CHANGE > MEETING > TRANSFER > AGREEMENT > COMMUNICATION > OTHER).
  Actors and amount come from the whole paragraph. Events in an email body also carry the email's
  sender and recipients as context actors.

Names are matched to `cast.yaml` (aliases, "Mr/Ms <surname>", rapidfuzz >= 88 so "Feldt" → Feld).
Relative dates ("last week", "this morning") are not resolved; they are reported as `undated_mentions`.
Identical (type, date, amount) events within one document are deduplicated. Lines that address an AI
system are excluded and reported as warnings (ADR-004). Actor vs mentioned in prose is a heuristic.

## Same-event matching and conflict detection (ADR-002, ADR-007)

1. **Candidate pairs:** same event type, different documents, both dated, within
   `CASE_MATCH_WINDOW_DAYS` (30). The date is never part of the similarity score: a conflict *is* one
   event with two dates. Undated events never merge; on strong evidence they are cross-referenced.
2. **Evidence by type:**

| Type | Match | Possible | Never |
|---|---|---|---|
| TRANSFER | same amount and currency | amount missing on one side, people/org overlap >= 0.5 | different amounts |
| COMMUNICATION | same sender, subject/description `token_sort_ratio` >= 80 | same sender, >= 60 | different senders |
| MEETING, AGREEMENT, CORPORATE_CHANGE, OTHER | people overlap >= 0.5 and (same day-precision date or paragraph `token_set_ratio` >= 60) | people overlap >= 0.5, ratio 40–60 | people overlap < 0.5 |

   People overlap uses the overlap coefficient |A∩B| / min(|A|,|B|), because one source often names
   fewer parties than another. Organisations count only when neither side names a person.
3. **Cluster:** union-find; clusters over 4 events flagged, not trusted.
4. **Classify:**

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

`evals/gold.yaml` (10 expected entries) and `evals/score.py`, which scores any chronology CSV.
Metrics: entry recall, date accuracy, citation correctness (quote found in cited doc and contains the
date text), conflicts caught and false conflicts, hallucinated entries, extras. Results are regenerated
into `evidence/` and shown in `docs/evaluation-report.md`.

## Sample case

Fictional matter *Brightwater Holdings Ltd v Feld & Others*; traps listed in `evals/TRAPS.md`.
