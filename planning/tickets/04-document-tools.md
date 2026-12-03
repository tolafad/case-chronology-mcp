# Ticket 04: `list_documents`, `read_document`, `search_documents`, `case://index`

**Tier:** Must · **Depends on:** 03

The first MCP tools. After this ticket the server is usable from the MCP Inspector.

## Prompt

```
Read CLAUDE.md first. Implement Ticket 04: wire the server and add list_documents,
read_document, search_documents and the case://index resource.

## Server wiring (server.py)
- Keep a module-level `mcp = FastMCP("case-chronology")` (needed by `mcp dev`).
- An AppContext dataclass holding settings, document source, cast and audit log.
  `configure(settings) -> AppContext` builds it (called by main() and by tests);
  a private `_ctx()` returns it, configuring lazily from Settings() on first use.
  This is the single place where config → infra → domain are wired.
- Error translation: CaseError → raise the SDK's ToolError (check the installed SDK, e.g.
  mcp.server.fastmcp.exceptions.ToolError) with message "<CODE>: <message>". Any other exception
  → log the stack trace to stderr and raise ToolError "INTERNAL: unexpected error". The client
  must never see a path or a stack trace.
- Every tool and the resource is wrapped with @audited (resource audited as tool "case://index").
- main(): configure logging (stderr), configure(Settings()), mcp.run() on stdio.

## Domain (pure)
- domain/text.py: `paginate(text, page, page_chars) -> (page_text, total_pages)`. Break at the
  last newline within the final 20% of a page when there is one, else at page_chars. Page out of
  range → CaseError INVALID_INPUT. Empty document → total_pages 1, empty text.
- domain/search.py: `search(docs, query, max_results)`:
  - Query split on whitespace into terms; a line matches when every term appears in it,
    case-insensitive. Terms are literal (no regex).
  - Snippet: the line, trimmed to 160 chars centred on the first term, with "…" where cut.
  - Results sorted by doc_id then line number; return {results, total_matches, truncated}.
  - Line numbers are 1-based on the normalised text; for PDFs prefix with the page ("p1 L4").

## Tools (docstrings are instructions to the model — say what, when and what comes back)
- list_documents(doc_type: str | None = None) -> {"documents": [DocumentSummary...]}
  doc_type validated against the known types; unknown → INVALID_INPUT listing valid values.
- read_document(doc_id: DocId, page: int >= 1 = 1, page_chars: 500..8000 = 4000)
  -> {doc_id, page, total_pages, text}. PDF pages are joined with "\n\n[Page n]\n\n" markers
  before paginating.
- search_documents(query: 1..200 chars, max_results: 1..50 = 10)
  -> {results: [{doc_id, snippet, line}], total_matches, truncated}
- Resource case://index → JSON: {"documents": [...summaries], "cast": [{canonical_id, name, kind,
  aliases}]}.
Use Annotated[..., Field(...)] constraints so they appear in the tool's JSON schema.

## Tests
- tests/domain/test_text.py and tests/domain/test_search.py (pure).
- tests/test_server.py through an in-process MCP client session (use the SDK's in-memory helper,
  e.g. create_connected_server_and_client_session — check the installed version; if none exists,
  explain and test via FastMCP's call_tool):
  - list_tools shows the three tools with input schemas that include the min/max constraints.
  - list_documents returns 14 for the sample case; doc_type="email" returns D02, D04, D07.
  - read_document D06 with page_chars=1000 → total_pages > 1; every page reachable; page beyond
    total → error "INVALID_INPUT"; doc_id "../x" → "INVALID_INPUT"; unknown → "DOC_NOT_FOUND".
  - search "Kestrel invoice" finds D08 and D11; search ".*" and "(" don't error and return only
    literal matches; max_results caps results and sets truncated.
  - resource case://index has 14 documents and 9 cast members.
  - Each tool call appends exactly one audit line; no document text or snippet appears in the
    audit log (assert a distinctive phrase from D06 is absent).
  - Nothing is written to stdout during any of the above (capfd).
  - An unexpected exception inside a tool surfaces as "INTERNAL: unexpected error" without the
    exception text.

## Manual check (Tola)
`CASE_ROOT=./sample_case uv run mcp dev src/case_chronology/server.py` opens the MCP Inspector
(needs Node.js). Call each tool once and save a screenshot as evidence/ticket-04-inspector.png.

## Done when
All Definition-of-Done checks pass; README (add a "Tools" section with the three tools),
status table and .claude/status.md updated. Commit: "feat: document tools and case index
(ticket 04)". Do not push.
```
