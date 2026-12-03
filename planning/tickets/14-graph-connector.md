# Ticket 14: Microsoft Graph connector (OneDrive / SharePoint)

**Tier:** Could · **Depends on:** 03, 04 · **ADR:** 006

A second implementation of the `DocumentSource` port. Domain code does not change.

## Prompt

```
Read CLAUDE.md and docs/adr/006-ports-and-adapters-layout.md. Implement Ticket 14: a read-only
Microsoft Graph document source.

## Investigate and decide first
Write docs/adr/010-graph-connector.md covering: app-only (client credentials) vs delegated
access; least privilege — prefer Sites.Selected / Files.SelectedOperations.Selected with access
granted to one site or folder over tenant-wide Files.Read.All; certificate vs client secret;
where secrets live (environment / OS credential store, never the repo). Check current Microsoft
Graph documentation for the permission names and note the date checked.

## Config
CASE_SOURCE = "local" (default) | "graph"; CASE_GRAPH_TENANT_ID, CASE_GRAPH_CLIENT_ID,
CASE_GRAPH_CLIENT_SECRET (SecretStr) or certificate path + thumbprint, CASE_GRAPH_DRIVE_ID,
CASE_GRAPH_FOLDER_ITEM_ID. Missing values with source=graph → startup error naming the variable.

## infra/graph_source.py (httpx + msal)
- Implements DocumentSource. Token via msal ConfidentialClientApplication, cached until expiry.
- list_ids: children of the configured folder only (not recursive), files with .txt/.md/.pdf,
  same DocId rules as the local store; duplicate stems → startup error.
- get: re-fetch item metadata; reject if parentReference.id is not the configured folder (the
  Graph equivalent of the path guard); size limit before download; download content; same parsing
  as local (share the txt/md/pdf decoding with infra/store.py — extract it into a helper).
- Cache by (item id, eTag). Retries: 429/503 honour Retry-After, max 3 attempts, then CaseError
  INTERNAL "document source unavailable".
- Never log tokens, secrets or content. Audit is unchanged (tool layer).
- server.configure chooses LocalDocumentSource or GraphDocumentSource from CASE_SOURCE.

## Tests (respx to mock httpx; no network — add a fixture that fails any real socket use)
- Listing filters types and bad stems; item outside the folder refused; oversize refused; 429
  then success; persistent 503 → INTERNAL; secrets absent from logs (caplog); domain and server
  tests run unchanged against a fake DocumentSource (proves the port works).

## Docs
RUNBOOK "Connecting to SharePoint/OneDrive": app registration steps, permission grant for
Sites.Selected, env vars. README next steps updated. Optional manual run against a Microsoft 365
developer tenant; save redacted output to evidence/graph-run.txt.

## Done when
All Definition-of-Done checks pass; ADR-010 + decisions.md line; status table and
.claude/status.md updated. Commit: "feat: read-only Microsoft Graph document source (ticket 14)".
```
