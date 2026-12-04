# ADR-010: Read-only Microsoft Graph document source

- **Status:** Accepted
- **Date:** 2026-12-04
- **Permission names checked:** 2026-12-04 against Microsoft Learn (see "Not verified" below).

## Context
Firms keep case documents in SharePoint or OneDrive, not on the machine running the server. Ports
and adapters (ADR-006) means a second `DocumentSource` is enough: the domain and the tools do not
change. The connector reads confidential material, so the main question is how little access it can
be given.

## Decision
`CASE_SOURCE=graph` selects `infra/graph_source.py`. It lists and reads the files **directly inside
one configured folder** (drive id + folder item id), read-only, over the Graph REST API with `httpx`.

| Question | Choice | Why |
|---|---|---|
| App-only or delegated | **App-only** (client credentials) | The server is an unattended process with no signed-in user; delegated flows need an interactive login and tie access to one person's whole account. |
| Permission | **`Sites.Selected`** (application), then a grant to one site; `Files.SelectedOperations.Selected` is the narrower option where the tenant supports it | Tenant-wide `Files.Read.All` / `Sites.Read.All` would expose every file in the tenant if the secret leaked. With `Sites.Selected` the app sees nothing until an admin grants it a named site, with the `read` role. |
| Secret or certificate | Either; **certificate preferred** | A certificate private key does not travel in an environment variable or screenshot the way a secret string does, and it can be rotated without the value ever being typed. A secret is allowed because many tenants start there. Exactly one must be set. |
| Where secrets live | Environment (`CASE_GRAPH_CLIENT_SECRET`, a pydantic `SecretStr`) or a key file outside the repo and outside `CASE_ROOT` | Never in the repo or the audit log. `SecretStr` prints as `**********`. |
| Folder scope | Not recursive; one folder | Same as the local store: a flat, auditable set of documents. |

### The Graph form of the path guard
- At startup the folder's children are listed (following `@odata.nextLink`); only files with `.txt`,
  `.md` or `.pdf` and a valid doc_id stem are indexed. Duplicate stems stop the server.
- On every read the item is fetched again and refused (`DOC_NOT_FOUND`) unless its
  `parentReference.id` is still the configured folder, it is still a file, and its name still
  gives the same doc_id. Size is checked from the metadata **and** from the downloaded body, before
  parsing.
- The bearer token goes to `graph.microsoft.com` only. A `@odata.nextLink` pointing elsewhere is
  refused. `/content` answers with a redirect to a pre-authenticated download URL on another host;
  it is followed by hand, over https only, **without** the token.
- Results are cached per document by `eTag`; a changed `eTag` is fetched again.
- `429` and `503` honour `Retry-After` (capped at 30 s), at most 3 attempts, then
  `INTERNAL: document source unavailable`. Other failures use the same message; the HTTP status goes
  to stderr, never the response body (it can carry tenant details).
- Tokens come from `msal` (`ConfidentialClientApplication`), which caches them until they expire.
  Tokens, secrets and document text are never logged; only error codes are.
- Parsing is shared with the local store (`infra/document_loader.py`), so a file reads the same
  from either source.

### Configuration consequence
`CASE_ROOT` stays required: `cast.yaml` is read from it, and the Word export must stay outside it.
With `graph`, it is a small local folder holding the cast list, not the documents. Whether the cast
should also come from the Graph folder is deferred.

## Consequences
- One more dependency family (`msal`, which pulls `cryptography`; `httpx` is now a direct
  dependency). `msal` currently caps `cryptography` below 51, so the lock holds 50.0.2; re-check with
  `pip-audit` when upgrading.
- The shared client credential is one identity for every user of this server; the audit log
  records tool calls but not which person at the firm made them (same gap as ADR-009).
- Document text still leaves the tenant when the client sends tool results to Claude; that remains a
  client-confidentiality decision for the firm (SECURITY.md).

## Not verified
- The exact grant call for `Files.SelectedOperations.Selected` on a single folder was not confirmed
  from primary documentation. The RUNBOOK documents the `Sites.Selected` site grant
  (`POST /sites/{site-id}/permissions`, role `read`), which is.
- No run against a real Microsoft 365 tenant has been made: the tests use a mocked Graph.
  The evidence file for a live run (graph-run.txt under evidence/) does not exist yet.
