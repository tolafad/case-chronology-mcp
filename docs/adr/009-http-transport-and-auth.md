# ADR-009: Optional HTTP transport with bearer-token auth (hash only)

- **Status:** Accepted
- **Date:** 2026-12-04

## Context
stdio is the default and stays unchanged: the server is a child process of one user's Claude, so
the operating system is the access control. A shared or remote deployment needs HTTP, and an HTTP
listener is reachable by anyone who can reach the port, and by any web page in a browser on the
same machine (DNS rebinding). So HTTP must come with authentication, and there must be no
unauthenticated HTTP mode.

## What the installed SDK offers (mcp 1.30.0, checked before coding)
- **Streamable HTTP:** `FastMCP.streamable_http_app()` returns a Starlette app (endpoint `/mcp`).
- **Auth hooks:** `token_verifier` (a `TokenVerifier` with `verify_token`) plus `AuthSettings`.
  `AuthSettings` requires an OAuth `issuer_url` and adds protected-resource metadata routes and a
  `resource_metadata` hint in the `WWW-Authenticate` header. It is built for OAuth 2.1, not for a
  fixed shared secret: a bare bearer token has no issuer to name.
- **DNS rebinding:** `TransportSecuritySettings` (allowed hosts and origins): an unlisted Host gets
  421, an unlisted Origin gets 403. The SDK switches it on by default only for loopback hosts.

## Options
1. Use `TokenVerifier` + `AuthSettings` with a made-up issuer URL.
2. A small ASGI middleware around the SDK's app that checks the bearer token, plus the SDK's own
   transport security for Host and Origin.

| | SDK auth hooks | Own middleware |
|---|---|---|
| Fits a hashed shared secret | No: needs an issuer and OAuth metadata that would be false | Yes |
| Code to maintain | Least | About 60 lines, unit-tested |
| Path to real OAuth | Direct | Replace the middleware with the SDK hooks (below) |
| Response on failure | Includes OAuth hints | `401`, `WWW-Authenticate: Bearer`, no detail |

## Decision
Option 2. `infra/http_auth.py` is a raw ASGI middleware (no `mcp` import) wrapped around the SDK's
app by `server.build_http_app`. The SDK's `TransportSecuritySettings` does the Host and Origin
checks, so that logic is not rewritten.

- **Config:** `CASE_TRANSPORT` (`stdio` default, or `http`), `CASE_HTTP_HOST` (127.0.0.1),
  `CASE_HTTP_PORT` (8765), `CASE_AUTH_TOKEN_SHA256`, `CASE_ALLOWED_ORIGINS`, and
  `CASE_ALLOWED_HOSTS` (an addition to the ticket: a server bound to a wildcard address is reached
  under some name, and without a way to list it every request would get 421). `transport=http`
  without the hash is a startup error. Binding to a wildcard address logs a warning.
- **Token:** the server stores only the hex SHA-256 of the token. A request's token is hashed and
  compared with `hmac.compare_digest`. `scripts/make_token.py` prints a new
  `secrets.token_urlsafe(32)` token and its hash. A fast hash is acceptable because the token has
  256 bits of entropy; a slow password hash is for guessable secrets.
- **Order of checks:** bearer first, then Host and Origin. An unauthenticated caller learns nothing
  about the other rules. Missing or wrong token: `401`, `WWW-Authenticate: Bearer`, one fixed body.
  Unlisted Origin: `403`. Unlisted Host: `421`.
- **Audit:** every record has `client`: `stdio`, or `bearer:<first 8 hex characters of the hash>`
  over HTTP. The token is never logged. Rejected requests are logged without any credential.
- **SDK limit:** a session manager can run once per app, so `build_http_app` resets it; each app
  gets its own. That touches a private attribute of the SDK and is noted in the code.

## The OAuth path (not implemented)
Done properly this becomes OAuth 2.1 under the MCP authorization specification:

- The server is an **OAuth resource server**. An identity provider such as **Microsoft Entra ID**
  is the **authorization server**; the server never issues tokens or sees passwords.
- Each request carries a JWT access token. The server validates the **signature** (keys from the
  provider's JWKS endpoint), the **issuer**, the **audience** (this server's resource identifier,
  so a token issued for another API is refused), the **expiry**, and a **scope** such as
  `case.read` (and `case.export` for the Word export).
- It publishes **protected-resource metadata** (RFC 9728) so a client can discover which
  authorization server to use, and answers `401` with a `WWW-Authenticate` header pointing at it.
- In this code that means replacing `BearerAuthMiddleware` with a `TokenVerifier` and filling in
  the SDK's `AuthSettings`; the Host and Origin checks, the audit `client` field (then the token's
  subject rather than a hash prefix) and the tests' shape stay.

**Why bearer-by-hash is what is built here:** it protects a single-tenant deployment with one
shared secret, needs no identity provider, has no token-lifetime or revocation machinery beyond
rotating the hash, and cannot be mistaken for OAuth. It does not give per-user identity, expiry,
scopes or single sign-on, so it is not enough for a multi-user firm deployment; that needs the
OAuth path above.

## Consequences
- stdio behaviour and its tests are unchanged; the audit record gains one field.
- The token is a long-lived shared secret: rotate it by generating a new one and replacing the
  hash. Anyone holding it can use every tool, including the Word export when writing is enabled.
- TLS is not provided: over a network the server must sit behind a TLS-terminating proxy, or
  stay on a loopback address. A bearer token over plain HTTP can be read on the wire.
- The SDK's HTTP and auth code is still moving; the supported range is pinned by `uv.lock`
  (mcp 1.30.0 at the time of writing).

## Amendment (2026-12-05): OAuth implemented as a second mode (Ticket 16)
**Status of the OAuth path above: Implemented**, with two differences from the plan in "The OAuth
path (not implemented)":

1. **Beside bearer, not instead of it.** `CASE_AUTH_MODE` is `bearer` (default, unchanged) or
   `oauth`. Exactly one mode is active, and configuring both (a token hash and an issuer) is a
   startup error, so the mode in force is never ambiguous. Bearer stays because it works offline,
   needs no identity provider and suits a single-tenant local deployment. There is still no
   unauthenticated mode and no bypass flag (an `--insecure-no-auth` flag was considered in the
   ticket and dropped to keep this ADR's rule).
2. **The audit `client` field** is `oauth:<sub>` in oauth mode, with a separate `client_id` field
   (from `azp` or `client_id`). The other modes' records are unchanged.

What was built, and what the installed SDK (`mcp` 1.30.0) did and did not offer:
- **Used from the SDK:** `TokenVerifier` and `AuthSettings`. With them the SDK authenticates the
  request, answers `401` with `WWW-Authenticate: Bearer error="invalid_token", resource_metadata=...`
  and enforces `required_scopes=["case.read"]` on the whole endpoint (`403 insufficient_scope`).
- **Added around it** (`OAuthScopeGuard`, a raw ASGI layer): the SDK's scope check is endpoint-wide,
  so the per-tool scope (`case.export` for `export_chronology_docx`) is checked by reading the
  JSON-RPC body of an authenticated POST (single message or batch, capped at 1 MiB) and answering
  `403 insufficient_scope` before the tool runs. The same layer serves the protected-resource
  metadata (RFC 9728) itself, because the SDK would advertise only the required scopes and so omit
  `case.export`. A missing or invalid token passes through untouched, so the SDK stays the single
  source of the 401.
- **Token validation** (`infra/oauth.py`, no `mcp` import): PyJWT with an asymmetric-only algorithm
  allow-list (never `none` or HS*), `iss`, `aud` (equal to `CASE_AUTH_AUDIENCE`, the MCP endpoint
  URL), `exp` and `nbf` with 30 s skew, required `sub` and a client id. Signing keys come from a
  small JWKS cache on `httpx` (5-minute lifetime; one forced refresh per 30 s for an unknown key id;
  discovery of `jwks_uri` from the issuer's OpenID configuration, which must be on the issuer's own
  origin; no redirects). An unreachable provider fails closed. Issuer, audience and JWKS URLs must be
  https (http only for localhost, for the Keycloak test set-up).
- **Private SDK attributes:** the module-level `mcp` is created before the mode is known, so
  `build_http_app` sets `mcp.settings.auth` (public) and `mcp._token_verifier` (private), next to the
  existing `_session_manager` reset. The caller identity for the audit log is read from the request
  behind the current call (`mcp.get_context().request_context.request`).
- **Local testing:** `docker-compose.yml` runs Keycloak 26.8.2 on `127.0.0.1` with a realm import
  (`deploy/keycloak/`, test-only values, scopes `case.read` and `case.export`, an audience mapper,
  **no client secret**: Keycloak generates it and it is copied into the shell). Keycloak's handling of
  `${VAR}` placeholders in realm imports is not clearly documented for plain `--import-realm`, and
  placeholder substitution has had an injection advisory, so it is not used. The automated tests need
  no Keycloak: keys are generated per run and the JWKS is stubbed.
- **Not done here:** a run against a real Keycloak (manual check, RUNBOOK 6b) and against Claude Code
  (Ticket 23). Refresh-token handling, token revocation checks and per-user rate limits are out of
  scope: tokens are short-lived by the provider's configuration.
