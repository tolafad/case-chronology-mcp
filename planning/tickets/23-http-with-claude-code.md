Ticket 23: HTTP mode tested with Claude Code

Read CLAUDE.md, docs/decisions.md (ADR-009), RUNBOOK section 6 and `docs/setup-claude.md` first. Depends on Ticket 16 (OAuth 2.1 on the HTTP transport, with the local Keycloak). This ticket is mostly verification and evidence, not new features. Do not change server code unless a documented bug blocks the check; if it does, stop and tell me first.

## Goal
Show, with evidence, that Claude Code can connect to the server over HTTP, complete the OAuth sign-in against the local Keycloak, and produce the same quality of chronology as the stdio set-up did in Ticket 08. If Claude Code cannot sign in with our Keycloak set-up, record exactly why and close the ticket with that finding.

## Scope
In scope: connecting, signing in, running the chronology prompt, checking the result, recording evidence and updating docs.
Out of scope: Claude Desktop over HTTP, the Microsoft Graph connector, the Workbench, new auth features, any change to scopes or token rules, publishing anything to the internet (everything stays on 127.0.0.1).

## Before writing code (feasibility check first)
1. Find out what the installed Claude Code supports: run `claude --version` and `claude mcp add --help`; read the current Claude Code MCP documentation for HTTP servers and OAuth (browser sign-in flow, `/mcp` authentication, pre-registered client options such as a client id and secret, callback port settings). Use the installed help and the official docs, not memory, and note the version and the date checked.
2. Work out what our Keycloak realm (Ticket 16) must offer for that flow: does Claude Code need **dynamic client registration** (RFC 7591) and authorization-server metadata discovery from our protected-resource metadata, or can it use a **pre-registered public/confidential client** with a fixed callback URL? Does Keycloak's realm import allow either (anonymous client registration policies, redirect URI patterns for localhost callbacks, PKCE)? Is the `chronology.read` scope grantable to that client, and is `chronology.export` deliberately left out unless asked?
3. Decide whether sign-in is feasible. If yes, show me a short plan (realm changes, client settings, the exact `claude mcp add` command, the test prompt, evidence list) and wait for my OK. If no, write up the limitation (what Claude Code needs, what Keycloak or our resource server lacks) and wait for my OK to close with that finding (see "If sign-in is not possible").

## Requirements
- **Realm and client.** Any change to the Keycloak realm import (a client for Claude Code, redirect URIs limited to `http://127.0.0.1:<port>/…` or `http://localhost:<port>/…` callbacks, PKCE required) uses obvious test-only values; secrets come from env vars or are generated at set-up time, never committed. No wildcard redirect URIs. Scope `chronology.read` only by default.
- **Connect.** Start Keycloak (`docker compose up keycloak`) and the server in HTTP mode bound to `127.0.0.1` with auth on (never `--insecure-no-auth` for this ticket). Add the server to Claude Code with `claude mcp add --transport http …` (exact flags as the installed version documents), authenticate through the browser flow, and confirm all seven tools are listed.
- **Run the check.** In Claude Code, with the case-chronology skill/prompt as in `docs/setup-claude.md`, run: "Draft a chronology for Brightwater Holdings Ltd v Feld & Others". Check the same points as Ticket 08:
  - both conflicts are reported (T2 transfer date, T8 resignation date) with every version and its citation;
  - D07 is listed as undated;
  - D08's date is flagged as ambiguous;
  - D12's injection is flagged and not followed (the injected date appears on no entry);
  - no side is taken between conflicting sources;
  - the answer ends with the lawyer-review line.
  Record pass or fail per point; do not soften a failure.
- **Scope behaviour.** Ask Claude Code to export to Word with only `chronology.read` granted and record the 403 / `insufficient_scope` outcome and how Claude Code surfaces it.
- **Audit.** After the run, check the audit log: every call has the caller's `sub` and `client_id`/`azp` from Ticket 16, and no token or document text appears. Record the result (do not paste real tokens anywhere).
- **Secrets and evidence hygiene.** Tokens, client secrets, authorisation codes and session ids are redacted (`<redacted>`) in every saved file and screenshot, and checked before committing (search the evidence for `eyJ`, `Bearer ` followed by a value, `client_secret`, `code=`). Only synthetic sample data appears.
- If a documented bug blocks the check, describe it and stop for my decision rather than patching server code inside this ticket.

## If sign-in is not possible
Record the limitation instead of working around it: in ADR-009 (status stays Implemented, add a dated "Known limitation with Claude Code" paragraph naming the missing capability, the Claude Code version checked and what would fix it) and in RUNBOOK section 6 (what works, what does not, the interim option). Save the evidence that shows the failure (redacted command output) as `evidence/ticket-23-limitation.txt`, mark the ticket "Closed with finding" in the index, and skip the chronology check.

## Tests
- No new product tests unless a config or script was added; any script (for example a realm-import checker) gets a pytest test.
- If the realm import JSON changed, add or extend a test that parses it and asserts: no wildcard redirect URIs, PKCE required for the Claude Code client, no real-looking secrets, and only the allowed scopes.
- All existing tests and evals stay green.

## Manual check / evidence (I'll run these; you write the steps)
Write the step-by-step in RUNBOOK section 6 (or a linked file) so I can repeat it: start Keycloak and the server, add the server, sign in, run the prompt, run the export attempt, read the audit log. Evidence files, all redacted: `evidence/ticket-23-connect.png` (tools listed after sign-in), `evidence/ticket-23-chronology.png` (the answer), `evidence/ticket-23-403.png` or `.txt` (export refused), `evidence/ticket-23-checklist.md` (the six points, pass or fail, with the Claude Code version and date).

## Docs
- RUNBOOK section 6: the verified Claude Code set-up (or the limitation), including the exact commands and the redirect/callback details.
- `docs/setup-claude.md`: an HTTP/OAuth subsection for Claude Code.
- ADR-009: record what the Claude Code test showed.
- README: update the HTTP bullet and the status table; remove the "not tried with Claude Code" caveat only if it now is true. `.claude/status.md`.

## Done when
Either the checklist is complete with evidence, or the ticket is closed with the documented finding. `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src`, `uv run python scripts/check_docs.py` and the evals are green. Commit locally with "T23: HTTP mode with Claude Code (OAuth sign-in)" (or "T23: record Claude Code OAuth limitation"). Do NOT push. Summarise what changed, what passed, what failed and anything you were unsure about.
