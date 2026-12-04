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
