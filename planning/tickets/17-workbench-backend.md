Ticket 17: Workbench backend (FastAPI + MCP client)

Read CLAUDE.md first and follow its rules. This ticket starts the "Chronology Workbench": a local web app on top of our existing case-chronology MCP server. T17 is the backend only, with no HTML yet (that's T18).

## Goal
A FastAPI app that starts ONE MCP client session to our server over stdio at startup (exactly as Claude Desktop does) and exposes its tools as a small REST API. The MCP server code must not change in this ticket.

## Before writing code
1. Read src/case_chronology/server.py (or wherever the tools are defined) and list each tool's exact name, parameters and return shape. Do not guess signatures. The tools are: list_documents, read_document, search_documents, extract_events, build_chronology, person_timeline, export_chronology_docx.
2. Show me a short plan (files, endpoints, how tool results are parsed, error mapping) and wait for my OK.

## Design
- New package: src/workbench/ with:
  - config.py: settings from env vars: CASE_ROOT, CASE_AUDIT_LOG (both required and absolute; fail fast at startup with a clear message), CASE_WORKBENCH_HOST (default 127.0.0.1), CASE_WORKBENCH_PORT (default 8000)
  - mcp_client.py: a `ChronologyClient` class wrapping the MCP Python SDK (`ClientSession` + `stdio_client` + `StdioServerParameters`). Launch the server with `sys.executable -m case_chronology.server` and pass CASE_ROOT/CASE_AUDIT_LOG in its env. Open it in FastAPI's lifespan using an AsyncExitStack and close it on shutdown. Guard calls with an asyncio.Lock (one session, requests serialised). Parse tool results from `structuredContent` when present, otherwise from the JSON in the text content. A result with `isError` raises a typed `ToolError`.
  - models.py: Pydantic response models matching the tool outputs
  - app.py: FastAPI app and routes
- Add dependencies with uv: fastapi, uvicorn. Dev dependency: httpx (for TestClient).

## Endpoints (JSON)
- GET  /health → {"status": "ok", "tools": [names from list_tools]}. Returns 503 if the MCP session isn't up.
- GET  /documents → list_documents
- GET  /documents/{doc_id}?page=1 → read_document
- POST /search with body {"q": ...} → search_documents (changed from GET: terms stay out of URLs, ADR-012)
- GET  /documents/{doc_id}/events → extract_events
- POST /chronology → build_chronology (POST because it is the expensive call; no request body)
- POST /people/timeline with body {"name": ...} → person_timeline (changed from GET, ADR-012)

## Validation and errors
- doc_id must match ^[A-Za-z0-9_-]{1,64}$, page must be >= 1, q must be 1–200 chars, name must be 1–100 chars. Return 422 otherwise, before any MCP call.
- Unknown doc id or other tool error → 404 or 400 with the tool's error message.
- MCP session dead or timed out → 503. Use a 30 s timeout per tool call.
- Never put the browser's input into a file path; the backend only passes ids and queries to the MCP tools.

## Security and logging
- Bind to 127.0.0.1 by default. No CORS middleware (the page will be served from the same origin in T18).
- Request logging: method, path, status and duration ONLY. Never log response bodies, query results or document text.
- No API keys are needed in this ticket.

## Tests (pytest)
- tests/workbench/test_api_integration.py: use `with TestClient(app) as client:` so the lifespan runs and the REAL server starts against sample_case/. Assert:
  - /health lists all 7 tools
  - /documents returns every sample document
  - /documents/D05_bank_transfer_note returns text with page 1 of n
  - POST /search for Kestrel returns at least one hit with a doc id
  - POST /chronology output contains both conflicts (D05 vs D06, D13 vs D14), lists D07 as undated, and flags D08's date as ambiguous
  - /documents/D07_email_osei_undated/events shows no dated events
- tests/workbench/test_api_errors.py: use a fake ChronologyClient injected via a FastAPI dependency override. Cover 422s for bad id/page/q, 404 for an unknown id, 503 when the client raises a connection error, and that a tool error message is passed through.
- All existing tests must still pass.

## Done when
- `uv run pytest` is fully green.
- `uv run uvicorn workbench.app:app --host 127.0.0.1 --port 8000` starts on Windows, and I can curl /health, /documents and /chronology.
- README has a "Workbench backend" section: what it does, the architecture (page → FastAPI → MCP client → stdio server), env vars, the run command and the endpoint list.
- docs/decisions.md has a new entry: why the backend is an MCP client over stdio (it reuses the exact server Claude Desktop uses, with one audit log and one set of rules) rather than importing the tool functions directly.
- Save the curl output for /health and /chronology to evidence/ticket-17-health.txt and evidence/ticket-17-chronology.txt.
- Commit locally with message "T17: workbench backend (FastAPI + MCP client)". Do NOT push. Then summarise what changed, the test results and anything you were unsure about.
