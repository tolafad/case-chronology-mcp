# TypeScript `search_documents`

A TypeScript MCP server exposing one tool, `search_documents`, with the same contract as the Python
server (ADR-011). It shows the TypeScript MCP SDK and zod alongside the Python implementation, and a
script proves the two answer identically.

## In scope
- `search_documents(query 1..200 characters, max_results 1..50 = 10)` over **`.txt` and `.md`**
  files directly inside `CASE_ROOT`. Output: `{results: [{doc_id, snippet, line}], total_matches,
  truncated}`, `line` like `L12`.
- The same safety rules as Python: doc ids match `^[A-Za-z0-9_-]{1,64}$`, top-level files only, no
  hidden files, no symlinks (checked with `lstat`), real path inside the root, size limit,
  errors as `CODE: message` without paths, nothing on stdout except the protocol, one audit JSON
  line per call (`ts, tool, client, args, outcome, duration_ms, result_count, error_code`) that
  never contains document text, and a write failure refuses the call (fails closed).

## Out of scope
PDF files (they are skipped), the other tools, the resource and prompt, HTTP transport, the Word
export. Use the Python server for those.

## Run
Needs Node 22+ (vitest 5 requires it).

```bash
cd ts
npm ci
npm run build
CASE_ROOT=../sample_case node dist/index.js            # MCP server over stdio
CASE_ROOT=../sample_case node dist/cli.js search "Kestrel invoice" 5   # prints the JSON result
```

PowerShell: `$env:CASE_ROOT="../sample_case"; node dist/cli.js search "Kestrel invoice"`.

## Configuration
| Variable | Default | Meaning |
|---|---|---|
| `CASE_ROOT` | required | Folder of case documents (must exist) |
| `CASE_MAX_FILE_MB` | `10` | Files larger than this are skipped (1 to 100) |
| `CASE_AUDIT_LOG` | `logs/audit.jsonl` | Where audit lines are appended |

## Checks
```bash
npm run lint    # tsc --noEmit (strict)
npm test        # vitest
python scripts/parity_check.py   # from the repo root, after `npm run build`
```

`parity_check.py` compares this tool with the Python search on 15 fixed queries over the sample
case's `.txt` and `.md` files; any difference fails CI.

## Layout
`src/search.ts` pure search (port of `domain/search.py`), `src/store.ts` file access and path rules,
`src/audit.ts`, `src/tool.ts` validation + audit + error translation, `src/server.ts` MCP wiring,
`src/cli.ts` the parity CLI, `src/index.ts` the stdio entry.
