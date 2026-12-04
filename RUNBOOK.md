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
| `args` | The request's arguments, shortened. Document ids and search words appear; document text never does |
| `outcome` | `ok` or `error` |
| `duration_ms` | How long the call took |
| `result_count` | How many items came back, where that applies |
| `error_code` | Empty when `ok`; otherwise one of the codes in section 6 |

A real sample, generated from the sample case (a successful search and a refused read):

<!-- sync:audit-sample:start -->
```json
{"ts":"2026-12-04T00:51:37.874165+00:00","tool":"search_documents","args":{"query":"Kestrel invoice","max_results":5},"outcome":"ok","duration_ms":2,"result_count":5,"error_code":null}
{"ts":"2026-12-04T00:51:37.864803+00:00","tool":"read_document","args":{"doc_id":"no_such_doc","page":1,"page_chars":4000},"outcome":"error","duration_ms":0,"result_count":null,"error_code":"DOC_NOT_FOUND"}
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

## 6. Common errors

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
| `INTERNAL: unexpected error` | A bug. The detail is in the MCP log, not shown to the user | Collect the MCP log and escalate (below) |

Where is the MCP log? Claude Desktop keeps it under `%APPDATA%\Claude\logs\` (the exact file name
is unconfirmed). It holds the server's messages, never document text.

## 7. Upgrade

1. Quit Claude Desktop.
2. In the repository folder: `git pull`, then `uv sync`, then `uv run pytest -q` (expect "passed").
3. Start Claude Desktop and confirm the tools list. The audit log and settings carry over.

## 8. Escalation

| Issue | Contact |
|---|---|
| Server or install problems | TODO: service desk contact |
| Wrong or missing chronology entries | TODO: the matter's supervising lawyer |
| Suspected leak or security issue | TODO: security contact (and see [SECURITY.md](SECURITY.md)) |
