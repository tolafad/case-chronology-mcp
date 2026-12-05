Ticket 18: Workbench page skeleton

Read CLAUDE.md first and follow its rules. Depends on Ticket 17 (the Workbench backend). This ticket adds the first page of the Chronology Workbench on top of that backend. Nothing in `src/case_chronology/` (the MCP server) changes.

## Goal
One plain web page, served by the Workbench FastAPI app at `/`, that lists the case documents and builds a chronology table at the press of a button, always under a "Draft — requires lawyer review" banner.

## Scope
In scope:
- A single page served from `src/workbench/static/`: plain HTML, CSS and JavaScript.
- Document list (from `GET /documents`) and a "Build chronology" button (calls `POST /chronology`) that renders a table.
- A permanent review banner and the security headers below.
- A backend endpoint returning structured rows, if one is needed (see "Before writing code").

Out of scope:
- Conflict highlighting, citation side panel and the flagged-content box (Ticket 19).
- The Ask Claude panel (Ticket 20), exports and the audit view (Ticket 21).
- Browser tests (Ticket 22). Any framework, bundler, build step, npm dependency or external CDN, font or image.

## Before writing code
1. Read what `POST /chronology` (Ticket 17) and the server's `build_chronology` tool return today. If it only gives Markdown plus a CSV string, the page needs structured rows. Propose how to get them. Options to weigh: (a) a new Workbench endpoint (for example `POST /chronology/rows`) that parses the tool's CSV into rows, (b) calling the tools another way, (c) changing the server. Prefer (a): the MCP server and its tool contract must not change without being asked (CLAUDE.md). Say which fields each row will carry (entry id, date, status, description, actors, citations, conflict versions, ambiguous flag).
2. Show me a short plan (files, endpoints, row shape, page layout, header list) and wait for my OK.

## Requirements
- `GET /` returns the page; static files are served from `src/workbench/static/` only (no directory listing, no path built from user input).
- The page:
  - loads the document list on start and shows doc id, type and title/summary as the API returns them;
  - has a "Build chronology" button; while a request runs the button is disabled and a status line says so; failures show a short error message from the API, never a stack trace;
  - renders one table row per chronology entry with the columns date, status, description, people, sources.
- Banner: "Draft — requires lawyer review", permanent, at the top, not dismissible, present in every state (loading, error, empty).
- All document text and tool output is inserted with `textContent` (or `createTextNode`). `innerHTML`, `outerHTML`, `insertAdjacentHTML` and `document.write` are not used anywhere in the page's JavaScript.
- Response headers on every Workbench response:
  - `Content-Security-Policy: default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'`
  - `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`.
  - No inline scripts or inline styles in the HTML (the CSP would block them).
- No external requests of any kind (no CDN, no web fonts, no analytics).
- Binds to 127.0.0.1 by default (unchanged from Ticket 17). No CORS middleware.
- Logging stays method, path, status and duration only. Never log document text or API responses.
- No secrets and no API keys in this ticket.
- Accessible basics: semantic HTML (`header`, `main`, `table` with `th scope`), labelled button, visible focus, readable contrast. The banner uses text, not only colour.

## Tests
- `tests/workbench/test_page.py` (pytest, FastAPI TestClient with the real lifespan against `sample_case/`, or the fake client from Ticket 17 where the real server is not needed):
  - `GET /` returns 200, `text/html`, contains the banner text, and carries the CSP, `nosniff` and `Referrer-Policy` headers with the exact CSP value above.
  - the HTML contains no `<script>` without `src`, no `style=` attributes and no `http://` or `https://` URLs.
  - the static JS file contains none of `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, `eval(`.
  - the endpoints the page calls (`/documents`, the chronology rows endpoint) return the documented shapes: every sample document listed; rows include both conflicts, the undated D07 entry and D08's ambiguous date.
  - a static path with `..` or an encoded `..` returns 404 and never reads outside `src/workbench/static/`.
- If a new rows endpoint was added: unit tests for the CSV/rows parsing, including a description that starts with `=` or contains commas, quotes and newlines.
- All existing tests and evals stay green.

## Manual check / evidence
Run the app (`uv run uvicorn workbench.app:app --host 127.0.0.1 --port 8000`), open `http://127.0.0.1:8000/`, press the button and confirm the table fills. Save a screenshot to `evidence/ticket-18-page.png` (sample data only). Save `curl -sI http://127.0.0.1:8000/` output to `evidence/ticket-18-headers.txt`.

## Docs
- README "Workbench" section (extend the Ticket 17 section): the page, how to open it, the banner, the security headers.
- `docs/decisions.md` and a short ADR if a rows endpoint or a CSP choice was a real decision (why plain JS with no framework, why same-origin only).
- Update the README status table and `.claude/status.md`.

## Done when
`uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src` and the evals are green; the manual check is done; docs are updated. Commit locally with "T18: workbench page skeleton". Do NOT push. Summarise what changed, the test results and anything you were unsure about.
