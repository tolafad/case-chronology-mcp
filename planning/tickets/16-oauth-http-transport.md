Ticket 16: OAuth 2.1 on the HTTP transport

Read CLAUDE.md, docs/decisions.md (especially ADR-009) and RUNBOOK section 6 first. ADR-009 describes the planned OAuth design and the existing bearer-token mode; this ticket builds OAuth as a second mode beside the bearer one (design decided with the owner: see "Auth modes"). If anything below conflicts with ADR-009, stop and tell me rather than picking one.

## Scope
OAuth on the server's HTTP transport only. Out of scope: the Microsoft Graph connector, connecting Claude Code over HTTP, and the TypeScript version. Don't change those.

## Goal
When the server runs over streamable HTTP with `CASE_AUTH_MODE=oauth`, every MCP request must carry a valid OAuth 2.1 bearer token. The server acts as an OAuth **resource server**, following the MCP authorization spec: it validates tokens but never issues them. Stdio mode is unchanged and needs no auth.

## Before writing code
1. Check the installed MCP Python SDK version and its current auth support (for FastMCP: token verifier, AuthSettings, protected resource metadata). Use the SDK's built-in auth hooks rather than hand-rolled middleware where they exist. Read the installed package's code or docs; don't rely on memory.
2. For local testing, use Keycloak in Docker Compose, with a realm, a confidential client and a test user, set up via a realm import JSON in the repo so it is reproducible.
3. Show me a short plan (files, config, token checks, scopes, tests) and wait for my OK.

## Auth modes (decided; this resolves the ADR-009 conflict)
ADR-009 says OAuth would replace the bearer-token middleware. The decision for this ticket is different, and the ADR is amended to match: **OAuth is added beside bearer, not instead of it.**
- `CASE_AUTH_MODE` selects the HTTP auth mode: `bearer` (the default, today's behaviour from Ticket 13, unchanged: `CASE_AUTH_TOKEN_SHA256`, `BearerAuthMiddleware`, the same tests) or `oauth` (this ticket). stdio ignores it and needs no auth.
- Exactly one mode is active. In `bearer` mode the `CASE_AUTH_ISSUER`/`CASE_AUTH_AUDIENCE`/`CASE_AUTH_JWKS_URL` settings must be absent; in `oauth` mode `CASE_AUTH_TOKEN_SHA256` must be absent. Setting both is a startup error, so the mode in force is never ambiguous.
- Why keep bearer: it works offline, needs no identity provider, is already tested and documented, and is the right choice for a single-tenant local deployment. OAuth is for per-user identity, expiry and scopes.
- The audit `client` field stays `stdio` or `bearer:<first 8 hex of the hash>` as today; in `oauth` mode it is `oauth:<sub>`, and the record also carries `client_id` (from `azp` or `client_id`) as a separate field. Existing audit consumers and the exact-key-set test change only by this addition, and only in oauth mode.
- Host and Origin checks (DNS rebinding) stay on in both modes, and the bearer-or-token check still runs first.
- No bypass flag exists in either mode.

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
  - HTTP mode refuses to start unless exactly one auth mode is fully configured (see "Auth modes"). There is no unauthenticated HTTP mode (ADR-009, Ticket 13); there is **no** `--insecure-no-auth` flag. For local development use bearer mode (`scripts/make_token.py`) or the local Keycloak.
  - Missing or inconsistent settings (for example `oauth` without an issuer, or both a token hash and an issuer set) stop startup with an error that names the variable, never a value.
- Audit log: in oauth mode add the caller's identity (`sub` as `client`, plus `client_id` from `azp`/`client_id`) to each tool-call entry. NEVER log the token itself or any claims beyond those.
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
  - HTTP mode with no auth mode configured, with `oauth` but no issuer/audience, and with both a token hash and an issuer, each refuse to start (error names the variable)
  - `bearer` mode is unchanged: every existing Ticket 13 test passes untouched
  - stdio mode still works with no auth
- All existing tests and evals must still pass.

## Manual check (I'll run these; you write the steps)
1. `docker compose up keycloak`, then start the server in HTTP mode.
2. curl a tool call without a token → 401 (save to evidence/ticket-16-401.txt).
3. Get a token for the test client (client-credentials grant) and curl a tool call → success (save to evidence/ticket-16-authorised.txt with the token replaced by <redacted>).
4. Get a token with only `case.read` and call export → 403 (save to evidence/ticket-16-403.txt).

## Docs
- ADR-009: status → Implemented, with a dated amendment: OAuth is a second mode beside bearer (`CASE_AUTH_MODE`), not a replacement, and there is no insecure flag. Update the `docs/decisions.md` line and the "OAuth path" section; add the new env vars to the README config table and RUNBOOK section 2 (the docs test requires every setting to be documented).
- RUNBOOK section 6: how to choose between bearer and oauth mode, how to run oauth mode, configure Keycloak, rotate keys, and read 401/403 errors.
- README security section: one paragraph on OAuth, scopes and what is logged.

## Done when
`uv run pytest` and the evals are green, the manual steps are written, and the docs are updated. Commit locally with "T16: OAuth 2.1 resource server for HTTP transport". Do NOT push. Summarise what changed, the test results and anything you were unsure about.
