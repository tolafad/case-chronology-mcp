# Case Chronology MCP Server

An MCP server that lets Claude build a dated, cited chronology of events from a folder of case documents.

> **Work in progress** – scaffold only; no tools are implemented yet.

## Setup

```bash
uv sync
uv run pytest -q
```

## Configuration (environment variables, prefix `CASE_`)

PowerShell:

```powershell
$env:CASE_ROOT = "C:\path\to\sample_case"
uv run python -m case_chronology.server
```

bash:

```bash
CASE_ROOT=./sample_case uv run python -m case_chronology.server
```

| Variable | Default | Notes |
|---|---|---|
| `CASE_ROOT` | required | existing directory of case documents |
| `CASE_OUTPUT_DIR` | none | required when `CASE_ALLOW_WRITE=true` |
| `CASE_ALLOW_WRITE` | `false` | enables the docx export only |
| `CASE_AUDIT_LOG` | `./logs/audit.jsonl` | JSON-lines audit log |
| `CASE_MAX_FILE_MB` | `10` | 1..100 |
| `CASE_DATE_ORDER` | `DMY` | `DMY` or `MDY` |
| `CASE_MATCH_WINDOW_DAYS` | `30` | 0..365 |
| `CASE_NAME_MATCH_THRESHOLD` | `88` | 50..100 |
