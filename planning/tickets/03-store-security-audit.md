# Ticket 03: CaseStore, path security, audit logging

**Tier:** Must · **Depends on:** 02 · **ADRs:** 005, 006

Infrastructure only: no MCP tools yet (Ticket 04 wires them).

## Prompt

```
Read CLAUDE.md first. Implement Ticket 03: the document store, path security and audit
logging. No MCP tools yet.

## Domain (pure — must pass tests/test_architecture.py)
- domain/models.py: add
  - LoadedDocument: doc_id, file_type ("txt"|"md"|"pdf"), pages: list[str] (txt/md = one page),
    size_bytes.
  - CastMember: canonical_id, name, kind ("person"|"organisation"), role (str|None),
    aliases: list[str]. Cast: members: list[CastMember] with a validator that canonical_ids are
    unique and no alias (case-insensitive) belongs to two members.
- domain/ports.py: typing.Protocol `DocumentSource` with `list_ids() -> list[str]` and
  `get(doc_id: str) -> LoadedDocument`. (The Graph connector in Ticket 14 will be a second
  implementation — like a Java interface with two @Repository beans.)
- domain/documents.py: `summarise(doc: LoadedDocument, date_order) -> DocumentSummary`:
  - title: first markdown "# " heading, else the Subject: header, else first non-empty line
    (max 120 chars).
  - doc_type: "email" (From: plus To: or Subject: in the first 15 lines), "witness_statement",
    "minutes", "bank_note" (PAYMENT ADVICE / PAYMENT NOTE / STANDING ORDER), "registry_note",
    "memo", else "document". Order of checks documented in the docstring.
  - doc_date + date_source ("header" | "none") from a `Date:`, `Date of meeting:`, `Payment date:`
    or `Execution date:` header line, using a small strict parser for "2 February 2024",
    "10 Mar 2024" and dd/mm/yyyy (respecting date_order). Ticket 05 replaces this parser with the
    full dates module — keep it in one private function so the swap is a one-line change.
  - pages = len(doc.pages) for PDFs, None otherwise.
  - Strip markdown emphasis (** and __) before reading headers.

## Infrastructure
- infra/cast_loader.py: load cast.yaml with yaml.safe_load into Cast (people → kind person,
  organisations → kind organisation). Missing file → empty Cast. Invalid file → CaseError INTERNAL
  with a safe message.
- infra/store.py: LocalDocumentSource(settings) implementing DocumentSource.
  - Builds an index at construction: top-level files in CASE_ROOT only (not recursive) with suffix
    .txt, .md or .pdf (case-insensitive). Skip hidden files (name starts with "."), files whose stem
    doesn't match the DocId pattern (log a warning to stderr), and symlinks. Skip any file whose
    resolve() is not inside CASE_ROOT.resolve(). Two files with the same stem → CaseError INTERNAL
    at startup naming the doc_id (not the path).
  - get(doc_id): validate with a pydantic TypeAdapter(DocId) → INVALID_INPUT on failure. Unknown id
    → DOC_NOT_FOUND. Before reading, re-check: still exists, not a symlink, resolve() inside the
    root, size <= CASE_MAX_FILE_MB → FILE_TOO_LARGE. (Re-checking at read time closes the gap
    between indexing and reading.)
  - txt/md: read bytes, decode UTF-8 with errors="replace", normalise newlines to "\n".
    pdf: pypdf, one string per page; any pypdf exception → CaseError INTERNAL "could not read
    document" (details to stderr only).
  - Cache loaded documents keyed by (doc_id, mtime_ns).
  - Error messages never contain absolute paths.
- infra/audit.py:
  - AuditLog(path, clock=utc_now): append one JSON line per record, creating the parent folder.
    Guard writes with a threading.Lock. Flush after each line.
  - `audited(tool_name, audit_log)` decorator that supports both sync and async functions
    (inspect.iscoroutinefunction). Record: ts (UTC ISO-8601), tool, args, outcome ("ok"|"error"),
    duration_ms, result_count, error_code.
  - Args sanitising: keep only argument names and values of type str/int/bool/None/list[str];
    truncate any string over 100 chars to 100 + "…[truncated]". Never log return values.
  - result_count: len(result) for lists; for dicts, len of the first of "documents", "results",
    "events", "entries" that exists; else None.
  - error_code: CaseError.code, or "INTERNAL" for any other exception. Re-raise the original error.
  - Fail closed: if the audit line cannot be written, raise CaseError INTERNAL "audit log
    unavailable" — an unaudited call must not return data.
- infra/logging_setup.py: configure the standard logging module to stderr only, level from
  CASE_LOG_LEVEL (add to Settings, default "INFO"). Never stdout.

## Tests
- tests/domain/test_documents.py: summaries for real sample docs: D04 → email, 10 Mar 2024;
  D01 → minutes, 2 Feb 2024; D07 → email, no date; D05 → bank_note, 14 Mar 2024, pages 1;
  D08 with date_order DMY → 3 Apr 2024, MDY → 4 Mar 2024.
- tests/domain/test_models.py: Cast rejects duplicate ids and colliding aliases.
- tests/infra/test_store.py (tmp_path fixtures, plus the real sample_case):
  - sample case indexes exactly the 14 documents; cast.yaml is not indexed.
  - hidden file skipped; unsupported suffix skipped; bad stem skipped.
  - duplicate stems (X.md + X.txt) → INTERNAL at startup, message has no path.
  - INVALID_INPUT for: "../x", "..\\x", "%2e%2e%2fx", "C:\\Windows\\win.ini", "/etc/passwd",
    "D01.md", "", a 65-char id.
  - unknown id → DOC_NOT_FOUND.
  - oversized file (max_file_mb=1, 1.5 MB file) → FILE_TOO_LARGE.
  - symlink inside root pointing outside → not indexed, and get() refuses it (skip on Windows if
    symlinks can't be created).
  - file deleted after indexing → DOC_NOT_FOUND, not a crash.
  - PDF D05 loads with one page containing "Execution date: 14/03/2024".
- tests/infra/test_audit.py: one line per call with all fields; sync and async functions; error
  path records the code and re-raises; long query truncated; a function returning a secret
  string — the secret never appears in the log file; audit path is a directory → call fails
  with INTERNAL (fail closed); timestamps are UTC (injected clock).
- tests/infra/test_cast_loader.py: sample cast loads 5 people + 4 organisations.
- tests/test_architecture.py still passes.

## Done when
All Definition-of-Done checks pass; README status table, docs/decisions.md (if you made a
design decision) and .claude/status.md updated. Commit: "feat: store, path guard and audit log
(ticket 03)". Do not push.
In your summary, explain typing.Protocol vs a Java interface, and how the decorator wraps both
sync and async functions.
```
