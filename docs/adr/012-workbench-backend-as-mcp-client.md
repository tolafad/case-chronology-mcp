# ADR-012: The Workbench backend is an MCP client over stdio

Date: 2026-12-07. Status: Accepted.

## Context
The Chronology Workbench is a local web app over the case documents. Its backend could import the
tool functions from `case_chronology`, or talk to the server the way Claude does.

## Decision
The backend (`src/workbench/`) is an **MCP client**. At startup it launches
`python -m case_chronology.server` and keeps one stdio session.

- It reuses the exact server Claude Desktop uses: one path guard, one set of lawyer-safety rules,
  one audit log. A second, in-process route to the documents could drift from those controls.
- The two packages never import each other (enforced by `tests/test_architecture.py`). The rule
  "only `server.py` imports `mcp`" applies to `case_chronology`; `workbench/mcp_client.py` imports
  the client side of the SDK.
- The child gets `CASE_ROOT`, `CASE_AUDIT_LOG` and, if set, the date-order and matching settings.
  Write mode and the HTTP transport are never passed on.
- One session, so calls are serialised with a lock, with a 30 s timeout each. If the child dies the
  API answers `503` until the workbench is restarted; there is no automatic reconnect.

## API choices
- **Search terms and person names are sent in POST bodies** (`POST /search`,
  `POST /people/timeline`), not in URLs as the ticket first had them. URLs end up in access logs,
  proxies and browser history, and in a disputes matter who was searched for is confidential. These
  are reads sent as POST, which is not textbook REST; the HTTP `QUERY` method would fit better but
  support was not checked. Both require `Content-Type: application/json` (`415` otherwise).
- Request log: method, **route template**, status, duration. uvicorn's access log is disabled.
  Document ids can name people, so the real path is not logged.
- No login, so: loopback only (`CASE_WORKBENCH_HOST` refuses anything else), only `127.0.0.1` and
  `localhost` accepted as `Host` (DNS rebinding), no CORS, `Cache-Control: no-store`, and the
  interactive API docs (which load from a CDN) are off.

## Consequences
- A process and a JSON round trip per call; negligible for one local user.
- Tools return what Claude needs. `build_chronology` gives Markdown and CSV only. **Decided
  2026-12-07: the Workbench parses the CSV**, so the server and its tool contract stay unchanged.
- `uvicorn ... --host 0.0.0.0` bypasses the host setting. The `Host` check still applies, but a
  caller can forge that header: do not do it. A shared deployment needs authentication and TLS.

## Possible future enhancement: structured chronology output
`build_chronology` could also return structured `entries` and `warnings` (opt-in, for example
`format="json"`, so Claude is not sent more text by default). The Workbench would then drop its CSV
parsing and no longer have to undo the spreadsheet formula guard, split `;`-joined fields, or call
`extract_events` per document for flagged content. It changes the tool contract, so it needs an
explicit decision. Not scheduled.
