# Ticket 13: Streamable HTTP transport with bearer-token auth

**Tier:** Could · **Depends on:** 08

Shows the OAuth/secure-transport skills the role asks for. stdio remains the default.

## Prompt

```
Read CLAUDE.md first. Implement Ticket 13: optional streamable HTTP transport with
authentication. stdio must keep working unchanged.

## Investigate first (report before coding)
Check the installed mcp SDK for: streamable HTTP support in FastMCP, built-in auth for HTTP
(e.g. a TokenVerifier / AuthSettings API), and Origin/host validation against DNS rebinding.
Summarise what exists, then choose: use the SDK's auth hooks if present, otherwise a small
Starlette/ASGI middleware. Record the choice in docs/adr/009-http-transport-and-auth.md.

## Config
- CASE_TRANSPORT = "stdio" (default) | "http"; CASE_HTTP_HOST (default 127.0.0.1);
  CASE_HTTP_PORT (default 8765); CASE_AUTH_TOKEN_SHA256 (hex SHA-256 of the bearer token — the
  server stores only the hash); CASE_ALLOWED_ORIGINS (list, default empty).
- transport=http without CASE_AUTH_TOKEN_SHA256 → startup error. There is no unauthenticated
  HTTP mode. Binding to 0.0.0.0 logs a warning.

## Behaviour
- Every HTTP request needs "Authorization: Bearer <token>"; the server hashes it and compares with
  hmac.compare_digest. Missing/invalid → 401 with "WWW-Authenticate: Bearer"; no detail on why.
- Requests with an Origin header not in CASE_ALLOWED_ORIGINS → 403.
- Tokens are never logged. The audit record gains "client": "bearer:<first 8 chars of hash>" for
  HTTP calls and "client": "stdio" otherwise.
- scripts/make_token.py prints a new random token (secrets.token_urlsafe(32)) and its SHA-256.

## ADR-009 must also cover the OAuth path
How this would become OAuth 2.1 per the MCP authorization spec: the server as a resource server,
an identity provider such as Microsoft Entra ID as the authorization server, validating JWT
issuer, audience, expiry and a scope like "case.read", and protected-resource metadata. State that
bearer-token-by-hash is the scoped-down version implemented here, and why.

## Tests (httpx against the ASGI app, no real network)
- No header → 401; wrong token → 401; right token → initialize + tools/list succeed and a tool
  call works; the token string is absent from logs and the audit file.
- Disallowed Origin → 403.
- transport=http without the hash → startup error.
- stdio tests still pass.

## Docs
RUNBOOK section "Running over HTTP" (generate token, set the hash, start, client config); README
next-steps updated; SECURITY.md rows for transport auth and DNS rebinding.

## Done when
All Definition-of-Done checks pass; ADR-009 + decisions.md line; status table and
.claude/status.md updated. Commit: "feat: optional HTTP transport with bearer auth (ticket 13)".
```
