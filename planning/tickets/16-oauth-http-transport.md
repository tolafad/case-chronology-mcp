Ticket 16: OAuth 2.1 on the HTTP transport

Read CLAUDE.md, docs/decisions.md (especially ADR-009) and RUNBOOK section 6 first. ADR-009 describes the planned OAuth design; this ticket builds it. If anything below conflicts with ADR-009, stop and tell me rather than picking one.

## Scope
OAuth on the server's HTTP transport only. Out of scope: the Microsoft Graph connector, connecting Claude Code over HTTP, and the TypeScript version. Don't change those.

## Goal
When the server runs over streamable HTTP, every MCP request must carry a valid OAuth 2.1 bearer token. The server acts as an OAuth **resource server**, following the MCP authorization spec: it validates tokens but never issues them. Stdio mode is unchanged and needs no auth.

## Before writing code
1. Check the installed MCP Python SDK version and its current auth support (for FastMCP: token verifier, AuthSettings, protected resource metadata). Use the SDK's built-in auth hooks rather than hand-rolled middleware where they exist. Read the installed package's code or docs; don't rely on memory.
2. For local testing, use Keycloak in Docker Compose, with a realm, a confidential client and a test user, set up via a realm import JSON in the repo so it is reproducible.
3. Show me a short plan (files, config, token checks, scopes, tests) and wait for my OK.

## Requirements
- Token validation (JWT via the issuer's JWKS, with keys cached and refreshed on an unknown kid):
  - signature
  - issuer == CASE_AUTH_ISSUER
  - audience == CASE_AUTH_AUDIENCE (the server's resource URL)
  - exp and nbf, with small clock skew
  - required scope
- Scopes:
  - `case.read`: list/read/search/extract/build/person_timeline
  - `case.export`: export_chronology_docx
- Responses:
  - missing or invalid token → 401 with a `WWW-Authenticate: Bearer` header that includes `resource_metadata`
  - valid token without the needed scope → 403 with `error="insufficient_scope"`
- Serve Protected Resource Metadata (RFC 9728) at `/.well-known/oauth-protected-resource`, naming the authorization server and supported scopes.
- Config from env vars only (the project's `CASE_` prefix; the host and port already exist as `CASE_HTTP_HOST` and `CASE_HTTP_PORT`): CASE_AUTH_ISSUER, CASE_AUTH_AUDIENCE, CASE_AUTH_JWKS_URL (optional, otherwise discovered from the issuer), CASE_HTTP_HOST (default 127.0.0.1), CASE_HTTP_PORT.
- Fail safe:
  - HTTP mode refuses to start if auth config is missing.
  - An explicit `--insecure-no-auth` flag is allowed ONLY when binding to 127.0.0.1, and it prints a warning to stderr.
- Audit log: add the caller's identity (`sub` and `client_id`/`azp`) to each tool-call entry. NEVER log the token itself or any claims beyond those.
- No secrets in the repo: the Keycloak realm file uses obvious test-only values, and client secrets come from env vars. Update .gitignore if needed.

## Tests (pytest, no network)
- Generate an RSA key pair in a fixture and serve its JWKS from a stub, so no real Keycloak is needed in CI.
- Cover:
  - valid token → tool call succeeds
  - no token → 401 + WWW-Authenticate with resource_metadata
  - expired, wrong issuer, wrong audience and bad signature → 401
  - read-only scope calling export → 403 insufficient_scope
  - the metadata endpoint returns the expected JSON
  - audit entries include `sub` and never contain the token string
  - HTTP mode without auth config refuses to start
  - `--insecure-no-auth` on 0.0.0.0 is refused
  - stdio mode still works with no auth
- All existing tests and evals must still pass.

## Manual check (I'll run these; you write the steps)
1. `docker compose up keycloak`, then start the server in HTTP mode.
2. curl a tool call without a token → 401 (save to evidence/ticket-16-401.txt).
3. Get a token for the test client (client-credentials grant) and curl a tool call → success (save to evidence/ticket-16-authorised.txt with the token replaced by <redacted>).
4. Get a token with only `case.read` and call export → 403 (save to evidence/ticket-16-403.txt).

## Docs
- ADR-009: status → Implemented, plus anything that changed from the plan and why.
- RUNBOOK section 6: how to run HTTP mode with auth, configure Keycloak, rotate keys, and read 401/403 errors.
- README security section: one paragraph on OAuth, scopes and what is logged.

## Done when
`uv run pytest` and the evals are green, the manual steps are written, and the docs are updated. Commit locally with "T16: OAuth 2.1 resource server for HTTP transport". Do NOT push. Summarise what changed, the test results and anything you were unsure about.
