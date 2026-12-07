# Runbook (IT service desk)

For the person installing and supporting the Case Chronology server on a lawyer's Windows
machine. No programming needed. If something here does not match what you see, stop and use the
escalation contacts at the end.

## What it is

A small program that Claude Desktop (or Claude Code) starts in the background. It reads one folder
of case documents, never changes them, and writes one log line for every request. It does not open
a network port. It stops when Claude is closed.

## 1. Install prerequisites

1. **uv** (the Python tool runner): follow https://docs.astral.sh/uv/ and check with `uv --version`
   in PowerShell. uv installs Python 3.12 itself when needed.
2. **The code:** clone or unzip this repository to a folder the user can read, for example
   `C:\Tools\case-chronology-mcp`.
3. In that folder run `uv sync` once. Then `uv run pytest -q` should end with "passed".
4. **Claude Desktop** or **Claude Code**, already signed in.

## 2. Configure

All settings are environment variables starting with `CASE_`. In Claude Desktop they go in the
`env` block of `claude_desktop_config.json` (see [docs/setup-claude.md](docs/setup-claude.md) for
the full file). Use absolute paths.

| Variable | Default | Example | Meaning |
|---|---|---|---|
| `CASE_ROOT` | none, required | `C:/Cases/Brightwater/documents` | The folder of case documents. Must exist. Read-only use |
| `CASE_AUDIT_LOG` | `./logs/audit.jsonl` | `C:/Cases/Brightwater/audit/audit.jsonl` | Where the log is written. Set it explicitly: the default is relative to wherever Claude starts the server |
| `CASE_ALLOW_WRITE` | `false` | `true` | Allows the Word export. Leave `false` unless asked |
| `CASE_OUTPUT_DIR` | none | `C:/Cases/Brightwater/exports` | Folder for Word files. Required when writing is allowed; must exist and must be outside `CASE_ROOT` |
| `CASE_MAX_FILE_MB` | `10` | `25` | Largest document accepted (1 to 100) |
| `CASE_DATE_ORDER` | `DMY` | `MDY` | How `03/04/2024` is read: `DMY` is 3 April, `MDY` is 4 March. Ask the lawyer which fits the documents |
| `CASE_MATCH_WINDOW_DAYS` | `30` | `45` | How far apart two dates may be and still be treated as the same event (0 to 365). A wider window finds more disagreements and raises more false alarms |
| `CASE_NAME_MATCH_THRESHOLD` | `88` | `90` | How close a spelling must be to a name on the cast list (50 to 100) |
| `CASE_LOG_LEVEL` | `INFO` | `WARNING` | Detail written to the client's MCP log (not the audit log) |
| `CASE_TRANSPORT` | `stdio` | `http` | `stdio` (Claude starts the server itself) or `http` (a service that clients connect to; section 6) |
| `CASE_HTTP_HOST` | `127.0.0.1` | `127.0.0.1` | HTTP only. The address to listen on. `0.0.0.0` means every network interface and logs a warning |
| `CASE_HTTP_PORT` | `8765` | `8765` | HTTP only (1 to 65535) |
| `CASE_AUTH_TOKEN_SHA256` | none | `9f86d0...` (64 hex characters) | HTTP only, **required**: the SHA-256 of the access token. The server never stores the token itself |
| `CASE_AUTH_MODE` | `bearer` | `oauth` | HTTP only: `bearer` (the shared token) or `oauth` (section 6b). Exactly one is active; setting both a token hash and an issuer stops the server at start |
| `CASE_AUTH_ISSUER` | none | `https://idp.example.com/realms/cases` | oauth only, **required**. https only (plain http is accepted for localhost, for the test Keycloak) |
| `CASE_AUTH_AUDIENCE` | none | `https://cases.example.com/mcp` | oauth only, **required**: this server's resource URL. A token issued for any other audience is refused |
| `CASE_AUTH_JWKS_URL` | discovered | `https://idp.example.com/realms/cases/protocol/openid-connect/certs` | oauth only, optional. Defaults to the `jwks_uri` in the issuer's OpenID configuration (which must be on the issuer's own origin) |
| `CASE_ALLOWED_ORIGINS` | empty | `https://app.example.test` | HTTP only: comma-separated web origins allowed to call the server. Leave empty unless a browser app needs it |
| `CASE_ALLOWED_HOSTS` | empty | `cases.example.test:8765` | HTTP only: comma-separated extra host names (with port) clients use to reach the server |
| `CASE_SOURCE` | `local` | `graph` | `graph` serves one SharePoint/OneDrive folder (section 6a). `CASE_ROOT` is still required: it holds `cast.yaml` |
| `CASE_GRAPH_TENANT_ID` | none | `contoso.onmicrosoft.com` | Graph only, required: the Entra ID tenant |
| `CASE_GRAPH_CLIENT_ID` | none | `00000000-...` | Graph only, required: the app registration's application (client) id |
| `CASE_GRAPH_DRIVE_ID` | none | `b!AbC...` | Graph only, required: the document library's drive id |
| `CASE_GRAPH_FOLDER_ITEM_ID` | none | `01ABC...` | Graph only, required: the folder whose files (not sub-folders) are served |
| `CASE_GRAPH_CLIENT_SECRET` | none | (a secret) | Graph only: set this **or** a certificate. Never put it in a file in the repo |
| `CASE_GRAPH_CERTIFICATE_PATH` | none | `C:\keys\case.pem` | Graph only: PEM private key (preferred over a secret) |
| `CASE_GRAPH_CERTIFICATE_THUMBPRINT` | none | `A1B2...` (40+ hex) | Graph only: thumbprint of the matching certificate uploaded to the app registration |

The case folder needs a `cast.yaml` listing the people and organisations (see `sample_case/cast.yaml`).
Only top-level `.txt`, `.md` and `.pdf` files are read.

## 3. Start and stop

- **Claude Desktop:** add the server to `%APPDATA%\Claude\claude_desktop_config.json`, then fully quit
  Claude Desktop from the tray icon and start it again. The tools list shows `case-chronology`.
  Claude starts the server by itself; to stop it, quit Claude Desktop.
- **Claude Code:** `claude mcp add ...` (see [docs/setup-claude.md](docs/setup-claude.md)), then
  `claude mcp list` should show it connected. Ending the Claude Code session stops the server.
- **Do not run the server by hand to "test" it** in a normal window: it waits for a client and
  prints nothing.
- **Quick check without Claude:** `uv run pytest -q` in the repository folder.

## 4. The audit log

One JSON line per tool call, appended to `CASE_AUDIT_LOG`. It never contains document text.

| Field | Meaning |
|---|---|
| `ts` | When, in UTC |
| `tool` | Which tool ran (`case://index` is the resource read) |
| `client` | `stdio`, or over HTTP `bearer:` plus the first 8 characters of the token's hash (identifies which token was used; the token itself is never logged) |
| `args` | The request's arguments, shortened. Document ids and search words appear; document text never does |
| `outcome` | `ok` or `error` |
| `duration_ms` | How long the call took |
| `result_count` | How many items came back, where that applies |
| `error_code` | Empty when `ok`; otherwise one of the codes in section 7 |

A real sample, generated from the sample case (a successful search and a refused read):

<!-- sync:audit-sample:start -->
```json
{"ts":"2026-12-04T01:04:19.285939+00:00","tool":"search_documents","client":"stdio","args":{"query":"Kestrel invoice","max_results":5},"outcome":"ok","duration_ms":4,"result_count":5,"error_code":null}
{"ts":"2026-12-04T01:04:19.280511+00:00","tool":"read_document","client":"stdio","args":{"doc_id":"no_such_doc","page":1,"page_chars":4000},"outcome":"error","duration_ms":0,"result_count":null,"error_code":"DOC_NOT_FOUND"}
```
<!-- sync:audit-sample:end -->

Show every call to one tool (PowerShell):

```powershell
Get-Content C:\Cases\Brightwater\audit\audit.jsonl | ForEach-Object { $_ | ConvertFrom-Json } |
  Where-Object tool -eq build_chronology
```

Show every failed call (PowerShell):

```powershell
Get-Content C:\Cases\Brightwater\audit\audit.jsonl | ForEach-Object { $_ | ConvertFrom-Json } |
  Where-Object error_code
```

The same with `jq` (macOS, Linux, or Windows with jq installed):

```bash
jq -c 'select(.tool == "build_chronology")' audit.jsonl
jq -c 'select(.error_code != null)' audit.jsonl
```

The server only appends to the log; it does not stop someone with access to the file from editing
it. Keep the log folder writable only by the service account where that matters.

## 5. Turning on the Word export

Off by default. To allow it:

1. Create an empty folder for exports that is **outside** the case folder, for example
   `C:/Cases/Brightwater/exports`.
2. Add `CASE_ALLOW_WRITE` set to `true` and `CASE_OUTPUT_DIR` set to that folder to the server's
   settings, then restart Claude.
3. Ask Claude to export the chronology. A new file is created in that folder, named after the
   matter and the time. Existing files are never overwritten.

If the output folder is missing, or inside the case folder, the server refuses to start.

## 6. Running over HTTP

Optional. The normal setup (sections 3 to 5) needs none of this: Claude starts the server itself and
nothing listens on the network. Use HTTP only when a service must stay running and several Claude
clients connect to it. There is no unauthenticated HTTP mode: the server will not start without a
token hash. For per-user sign-in with scopes and expiring tokens use OAuth mode instead (section 6b).

1. **Make a token.** In the repository folder run `uv run python scripts/make_token.py`. It prints
   `TOKEN=...` and `CASE_AUTH_TOKEN_SHA256=...`. Give the token to the people who need it, over a
   safe channel; it is shown once and never stored by the server.
2. **Set the hash** (not the token) and the transport, then start:

   ```powershell
   $env:CASE_ROOT = "C:\Cases\Brightwater\documents"
   $env:CASE_TRANSPORT = "http"
   $env:CASE_AUTH_TOKEN_SHA256 = "<the 64 hex characters printed above>"
   uv run python -m case_chronology.server
   ```

   It listens on `127.0.0.1:8765` (this computer only). Stop it with Ctrl+C or by ending the service.
3. **Connect Claude Code** (header syntax checked with `claude mcp add --help`):

   ```powershell
   claude mcp add case-chronology --transport http http://127.0.0.1:8765/mcp `
     --header "Authorization: Bearer <the token>"
   ```

   Claude Desktop's own config file starts local programs only; how it reaches an HTTP server
   depends on the app version and is not covered here.
4. **Rotate the token** by running `make_token.py` again and replacing the hash. The old token stops
   working at the next restart.

Rules to keep:

- **Stay on `127.0.0.1` unless you must not.** `CASE_HTTP_HOST=0.0.0.0` exposes the server to the
  whole network, and the server logs a warning. The server has no TLS: for anything beyond this
  computer, put it behind a proxy that provides HTTPS, or the token travels in clear text.
- A client that connects by a name other than `127.0.0.1` or `localhost` needs that name (with
  port) in `CASE_ALLOWED_HOSTS`, or the server answers `421`.
- Browser pages are refused (`403`) unless their origin is in `CASE_ALLOWED_ORIGINS`.
- Every call is audit-logged with `client` set to `bearer:` and the first 8 characters of the
  hash, so you can tell which token was used. Treat the token like a password.

## 6a. Connecting to SharePoint or OneDrive (Microsoft Graph)

Read-only, one folder, app-only access (ADR-010). Written from Microsoft's documentation and
tested against a mocked Graph only; **no live-tenant run has been made**, so expect to adjust a step.

1. **Register an app** in Microsoft Entra ID (App registrations, New registration, single tenant).
   Note the *Application (client) ID* and *Directory (tenant) ID*.
2. **Add the permission** under API permissions, Microsoft Graph, *Application permissions*:
   `Sites.Selected`. Do **not** add `Files.Read.All` or `Sites.Read.All`. A tenant admin must
   grant admin consent.
3. **Grant the app one site** (nothing is readable until you do). A tenant admin, or an app that
   holds `Sites.FullControl.All`, calls `POST https://graph.microsoft.com/v1.0/sites/{site-id}/permissions`
   with `{"roles": ["read"], "grantedToIdentities": [{"application": {"id": "<client id>", "displayName": "case-chronology"}}]}`.
   Use the `read` role. (PnP PowerShell's `Grant-PnPAzureADAppSitePermission` does the same.)
4. **Credential:** upload a certificate to the app and keep the private key outside the repo
   (preferred), or create a client secret. Set exactly one of `CASE_GRAPH_CERTIFICATE_PATH` (+
   `CASE_GRAPH_CERTIFICATE_THUMBPRINT`) or `CASE_GRAPH_CLIENT_SECRET`.
5. **Find the ids** with Graph Explorer as an admin: the drive id from `GET /sites/{site-id}/drives`,
   the folder id from `GET /drives/{drive-id}/root:/Path/To/Folder`.
6. **Set the variables** and start the server:

```powershell
$env:CASE_SOURCE="graph"; $env:CASE_ROOT="C:\cases\config"   # folder holding cast.yaml
$env:CASE_GRAPH_TENANT_ID="contoso.onmicrosoft.com"; $env:CASE_GRAPH_CLIENT_ID="<client id>"
$env:CASE_GRAPH_DRIVE_ID="<drive id>"; $env:CASE_GRAPH_FOLDER_ITEM_ID="<folder item id>"
$env:CASE_GRAPH_CERTIFICATE_PATH="C:\keys\case.pem"; $env:CASE_GRAPH_CERTIFICATE_THUMBPRINT="<thumbprint>"
uv run python -m case_chronology.server
```

A missing variable stops startup and names it. If every call returns
`INTERNAL: document source unavailable`, read stderr: it logs the HTTP status or the Entra error
code (never the secret). `401`/`403` usually means consent or the site grant (step 2 or 3) is missing.

## 6b. HTTP with OAuth sign-in (`CASE_AUTH_MODE=oauth`)

Use this instead of the shared token (section 6) when people should have their own identity,
tokens that expire, and scopes. The server is only a **resource server** (ADR-009): an identity
provider (Keycloak here; Microsoft Entra ID in production) signs the user in and issues access
tokens, and this server checks them. Exactly one mode is active: setting both
`CASE_AUTH_TOKEN_SHA256` and `CASE_AUTH_ISSUER` stops the server at start. There is no mode
without authentication.

**What is checked on every request:** the token's signature (keys fetched from the provider and
cached for 5 minutes, re-read once when an unknown key id appears), `iss` equals
`CASE_AUTH_ISSUER`, `aud` equals `CASE_AUTH_AUDIENCE`, `exp` and `nbf` (30 seconds of clock skew
allowed), and the scope. `case.read` is needed for any request; `case.export` is also needed to call
`export_chronology_docx`. Only asymmetric algorithms are accepted.

| Answer | Meaning |
|---|---|
| `401` + `WWW-Authenticate: Bearer error="invalid_token" ... resource_metadata="..."` | No token, or the token is invalid, expired, for another audience or issuer, or the provider's keys could not be loaded |
| `403` + `error="insufficient_scope"` | The token is valid but lacks `case.read` (any call) or `case.export` (the Word export). The header names the scope |
| `421` / `403` without `insufficient_scope` | Host or Origin not allowed (section 6 rules) |

Clients find the authorization server from `/.well-known/oauth-protected-resource/mcp` (no token
needed), which lists the issuer and both scopes.

### Try it with the local Keycloak
Everything below is for this computer only; Keycloak listens on `127.0.0.1`. The realm file
(`deploy/keycloak/case-chronology-realm.json`) holds test-only values and **no client secret**.

1. **Start Keycloak** (Docker Desktop must be running). The admin password is yours to choose and
   stays in your shell:

   ```powershell
   $env:KC_BOOTSTRAP_ADMIN_PASSWORD = "<choose one>"
   docker compose up keycloak
   ```

2. **Copy the client secret.** Open http://127.0.0.1:8080, sign in as `admin`, choose the realm
   `case-chronology`, Clients, `case-chronology-test-client`, Credentials, and copy the client
   secret into your shell (never into a file in the repository):

   ```powershell
   $env:CASE_KEYCLOAK_CLIENT_SECRET = "<the secret>"
   ```

3. **Start the server in oauth mode** (another terminal):

   ```powershell
   $env:CASE_ROOT = "./sample_case"
   $env:CASE_TRANSPORT = "http"
   $env:CASE_AUTH_MODE = "oauth"
   $env:CASE_AUTH_ISSUER = "http://127.0.0.1:8080/realms/case-chronology"
   $env:CASE_AUTH_AUDIENCE = "http://127.0.0.1:8765/mcp"
   uv run python -m case_chronology.server
   ```

4. **No token, expect 401.** `uv run python scripts/oauth_smoke.py no-token > evidence/ticket-16-401.txt`
5. **Token with `case.read`, expect success.**
   `uv run python scripts/oauth_smoke.py read > evidence/ticket-16-authorised.txt`
   (the script prints `<redacted>` instead of the token and the secret).
6. **Read-only token calling export, expect 403.**
   `uv run python scripts/oauth_smoke.py export-denied > evidence/ticket-16-403.txt`
7. Check the audit log: each call has `client` = `oauth:<sub of the token>` and a `client_id`, and
   no token text. Open the three evidence files and confirm no token or secret appears before you
   commit them.

Stop with Ctrl+C, and `docker compose down` for Keycloak.

### Rotating keys and reading failures
- **Key rotation** needs nothing on this server: when the provider starts signing with a new key,
  the next token carries a new key id, the server re-reads the key set (at most once every 30
  seconds) and accepts it. To force it, restart the server.
- Every rejection is logged without the token, as `token rejected: <reason>` where the reason is
  the kind of failure (for example `ExpiredSignatureError`, `InvalidAudienceError`,
  `InvalidIssuerError`, `InvalidSignatureError`, or `unknown signing key`).
  `could not load signing keys` means the provider is unreachable or its key URL is wrong: the
  server then refuses everything (fails closed).
- A token that works against Keycloak but gets `401` here nearly always has the wrong `aud`. In
  Keycloak the audience mapper in the `case.read` and `case.export` client scopes must name the
  exact `CASE_AUTH_AUDIENCE`.

## 6c. The Workbench backend (local web API)

Set `CASE_ROOT` and `CASE_AUDIT_LOG` (both absolute), then `uv run python -m workbench`. It listens
on `127.0.0.1:8000` (`CASE_WORKBENCH_PORT` changes the port) and starts its own copy of the server.
Stop it with Ctrl+C. It has no login: never expose it beyond this computer. Check it with
`curl http://127.0.0.1:8000/health`. A `503` means the server child is gone: restart the workbench.
Open `http://127.0.0.1:8000/` for the page. The endpoint list is in the README.
If start-up fails with `[winerror 10048]`, port 8000 is already in use, often by an earlier
workbench still running: stop it (Ctrl+C in its window) or set `CASE_WORKBENCH_PORT`. If you do not,
the browser keeps talking to the old one.

## 7. Common errors

| What the user sees | Cause | Fix |
|---|---|---|
| The server is not listed in Claude | Config file has a JSON mistake (a trailing comma), Claude was only closed and not quit, or `uv` is not found by Claude | Check the JSON, quit from the tray icon and reopen, put the full path to `uv.exe` in `"command"` ([setup-claude.md](docs/setup-claude.md)) |
| Server fails at start, MCP log mentions `root` and a required field | `CASE_ROOT` is not set | Add `CASE_ROOT` with an absolute path |
| Server fails at start, MCP log says the root must be an existing directory | `CASE_ROOT` points at a missing folder or a file. (A relative path is read from Claude's working directory, which is rarely where you expect) | Correct the path; use an absolute one |
| Server fails at start with `duplicate doc_id in case folder: <name>` | Two files share a name apart from the extension (`notes.txt` and `notes.pdf`) | Rename or remove one |
| `DOC_NOT_FOUND` | The document id is not in the folder. Only top-level `.txt`, `.md`, `.pdf` files with letters, digits, `_` and `-` in the name are indexed; hidden files and symlinks are skipped | Check the file name and location; restart Claude after adding files |
| `FILE_TOO_LARGE` | The file is over `CASE_MAX_FILE_MB` | Raise the limit (maximum 100) or split the file |
| `INVALID_INPUT` | The request was malformed: a bad document id, a page that does not exist, an unknown name for `person_timeline` | Read the message; it names what to correct |
| `WRITE_DISABLED` | Word export asked for while `CASE_ALLOW_WRITE` is not `true` | This is the safe default. See section 5 if the export is wanted |
| `INTERNAL: audit log unavailable` | The server could not write to `CASE_AUDIT_LOG`, so it refuses to answer (by design) | Make the path writable, check disk space and permissions, then retry |
| `INTERNAL: output directory unavailable` or `could not create the export file` | The export folder disappeared or is read-only | Check the folder and permissions |
| HTTP: `401` and nothing else | Missing, wrong or malformed token. The server never says which | Check the client sends `Authorization: Bearer <token>` with the token that matches the configured hash; make a new pair if unsure (section 6) |
| HTTP: `403` | The request came from a web page whose origin is not in `CASE_ALLOWED_ORIGINS` | Add the origin only if that page is meant to use the server |
| HTTP: `421` | The client reached the server by a host name that is not allowed | Add `name:port` to `CASE_ALLOWED_HOSTS`, or connect by `127.0.0.1` |
| HTTP (oauth): `401` with `resource_metadata` | No token, or an invalid, expired or wrongly addressed one | Get a fresh token from the identity provider; check its `aud` equals `CASE_AUTH_AUDIENCE` and its `iss` equals `CASE_AUTH_ISSUER`; see the server log for `token rejected: <reason>` |
| HTTP (oauth): `403` `insufficient_scope` | The token lacks `case.read`, or `case.export` for the Word export | Request the missing scope when getting the token |
| Server fails at start: `CASE_AUTH_ISSUER is required` (or `..._AUDIENCE`, or `only valid with CASE_AUTH_MODE=...`) | oauth mode is incomplete, or both modes are configured | Set the named variable, or remove the settings of the other mode |
| Server fails at start, MCP log says `auth_token_sha256 is required` | `CASE_TRANSPORT=http` without `CASE_AUTH_TOKEN_SHA256` (by design) | Set the hash (section 6) |
| `INTERNAL: unexpected error` | A bug. The detail is in the MCP log, not shown to the user | Collect the MCP log and escalate (below) |

Where is the MCP log? Claude Desktop keeps it under `%APPDATA%\Claude\logs\` (the exact file name
is unconfirmed). It holds the server's messages, never document text.

## 8. Upgrade

1. Quit Claude Desktop.
2. In the repository folder: `git pull`, then `uv sync`, then `uv run pytest -q` (expect "passed").
3. Start Claude Desktop and confirm the tools list. The audit log and settings carry over.

## 9. Escalation

| Issue | Contact |
|---|---|
| Server or install problems | TODO: service desk contact |
| Wrong or missing chronology entries | TODO: the matter's supervising lawyer |
| Suspected leak or security issue | TODO: security contact (and see [SECURITY.md](SECURITY.md)) |
