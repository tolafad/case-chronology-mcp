Ticket 24: Graph connector run against a real Microsoft 365 tenant

Read CLAUDE.md, docs/adr/010-graph-connector.md and RUNBOOK section 6a first. Depends on Ticket 14 (the Graph connector, tested only against mocked responses so far). Only synthetic sample data may be uploaded to any tenant. Do not change connector code unless a documented bug blocks the run; if it does, stop and tell me first.

## Goal
Run the existing read-only Graph connector once against a real Microsoft 365 developer tenant, with least-privilege permissions and the synthetic `sample_case/` documents, and save redacted evidence. If a developer tenant is not available, state plainly that the connector is tested against mocked Graph responses only.

## Scope
In scope: the eligibility check, the app registration and permission grant, uploading the synthetic documents, one run, redacted evidence, and docs.
Out of scope: changing the connector, any real client or personal data, tenant-wide permissions, write access, running in production, Claude Desktop or HTTP mode (the run uses the stdio server or the connector directly).

## Step 1: eligibility (do this first, then stop and report)
Check whether the user can get a Microsoft 365 Developer Program sandbox: read the current Microsoft 365 Developer Program page and FAQ for who qualifies and what the sandbox includes (SharePoint, OneDrive, Entra ID admin rights, an instant sandbox versus the other options), note the date checked, and check the sign-in state the user can reach. This step needs the user's account; do not create accounts, enter payment details or pass credentials. Show me what you found and wait for my decision.

**If not eligible (or I choose not to proceed):** close the ticket as "Closed: mocked only". Update the README (the status table row for ticket 14 and the Graph wording in "Limitations and next steps") and ADR-010 (a dated paragraph) to say plainly that the Graph connector is tested against mocked Graph responses only, no live-tenant run has been made, and RUNBOOK section 6a stays marked untested. Remove nothing that is true; add nothing that implies a live run happened. Skip all later steps.

## If eligible

### Before writing code
Show me a short plan (app registration, permissions, grant step, upload method, run command, evidence list, redaction checks) and wait for my OK. Re-read RUNBOOK section 6a and note any step that turns out to be wrong when followed for real; the corrections belong in the docs.

### Requirements
- **App registration (least privilege).** Prefer `Sites.Selected` (application) with a per-site grant using the `read` role, or `Files.SelectedOperations.Selected` if it works for a single folder; use the narrowest option that works. Never `Files.Read.All`, `Sites.Read.All` or any write permission. Record in ADR-010 and RUNBOOK 6a which permission was used, why the narrower options did or did not work (state what you tried and the error), and the exact grant call that worked (placeholders for ids). Resolve the earlier "not verified" notes in ADR-010 with what you observed.
- **Credential.** Prefer a certificate; a client secret is acceptable for a short-lived developer tenant. Created at set-up time, stored outside the repo (OS credential store or an env var in the user's shell), short expiry, deleted after the run. Never committed, never pasted into a file under version control, never logged. Set the variables only in the shell for the run.
- **Upload.** Upload the synthetic `sample_case/` `.txt`, `.md` and `.pdf` documents (not `cast.yaml`, which stays local per ADR-010) to one OneDrive or SharePoint folder created for this test. The folder contains only those files.
- **Run.** With `CASE_SOURCE=graph` and the `CASE_GRAPH_*` variables set, run the connector (via the server, or a small script under `scripts/` that lists and reads the documents), and record: the documents listed (count and doc ids), one document read, a size-limit and wrong-folder check if practical (for example reading an item id from a different folder is refused), a `build_chronology` over the Graph source compared with the local result (same conflicts), and the retry/error behaviour you observed (for example a 401 with a wrong secret gives `document source unavailable`).
- **Evidence** `evidence/graph-run.txt`: the commands run (with placeholders for ids) and their output, **redacted**: no tenant id or domain, no client id, no drive or item ids, no tokens, no user principal names, emails or display names, no secrets, no real URLs beyond `graph.microsoft.com`. Replace each with a labelled placeholder (`<tenant>`, `<client-id>`, `<drive-id>`). Before committing, search the file for the redaction patterns (GUID shapes, `@`, `.onmicrosoft.com`, `.sharepoint.com`, `eyJ`, `Bearer`, `secret`) and confirm none remain; add a test that applies those patterns to the committed evidence file.
- **Cleanup.** Delete the client secret or certificate and the test folder when done, or say in the summary what is left behind and who must remove it. Disable the sandbox's app if no longer needed.
- Only synthetic data in the tenant; if any real or personal data is found in the tenant, stop.

### Tests
- A pytest check on `evidence/graph-run.txt` that it exists, is non-empty, and matches none of the redaction patterns above.
- Any script added gets a unit test with a mocked Graph (reuse the respx fixtures from Ticket 14); no live call in the test suite, no network in CI.
- All existing tests and evals stay green.

### Manual check / evidence (I'll run the tenant steps; you write them)
Step-by-step instructions for the portal and PowerShell/Graph Explorer parts (creating the registration, granting the site permission, creating the folder, uploading, setting variables, running, cleaning up), written so they can be followed once more by a stranger. Mark each step "done" or "not done" in the summary.

### Docs
- RUNBOOK 6a corrected to what really worked; ADR-010 "Not verified" replaced with what was verified and when.
- README: status row for ticket 14 now says a live-tenant run was done (date, one line), or stays "mocked only". `.claude/status.md`: remove the waiting item.

## Done when
Either the live run is done with redacted evidence and corrected docs, or the ticket is closed "mocked only" with the README and ADR-010 updated. `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src`, `uv run python scripts/check_docs.py` and the evals are green. Commit locally with "T24: Graph connector live-tenant run" (or "T24: state that Graph is tested with mocks only"). Do NOT push. Summarise what changed, what was observed and anything you were unsure about.
