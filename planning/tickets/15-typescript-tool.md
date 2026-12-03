# Ticket 15: TypeScript version of `search_documents`

**Tier:** Could · **Depends on:** 04

Shows TypeScript MCP skills alongside Python, with a parity check proving identical behaviour.

## Prompt

```
Read CLAUDE.md first. Implement Ticket 15: a TypeScript MCP server exposing search_documents
with the same contract as the Python one. Don't change the Python code except to add a parity
script.

## ts/ package
- Node 20+, TypeScript strict, @modelcontextprotocol/sdk (current version — check its README for
  the server API), zod for input schemas, vitest for tests. package.json scripts: build, test,
  lint (tsc --noEmit). Pin versions; commit package-lock.json.
- Implements search_documents(query 1..200, max_results 1..50 = 10) over .txt and .md files in
  CASE_ROOT (PDF is out of scope here — document it). Same semantics as domain/search.py:
  normalisation, case-insensitive AND of literal terms, snippet rules, sort order, output shape.
- Same safety rules: DocId regex, top-level files only, no hidden files, no symlinks
  (lstat), realpath inside CASE_ROOT, size limit, nothing on stdout except the protocol,
  audit JSON lines with the same schema (tool, args truncated, outcome, duration_ms, result_count).
- A CLI entry `node dist/cli.js search "<query>" [max]` printing the tool's JSON result, for parity.

## Parity
scripts/parity_check.py: for a fixed list of 15 queries (including "Kestrel invoice", "Feldt",
".*", "(", unicode "≈", an empty-result query), compare the TS CLI output with the Python
domain search restricted to txt/md documents. Any difference fails with a diff.

## CI
New job: setup-node, npm ci, build, test, then run the parity script.

## Tests (vitest)
Validation errors, traversal ids rejected, symlink skipped (skip on Windows if needed), snippet
and ordering cases mirrored from the Python tests, nothing written to stdout outside the protocol.

## Docs
ts/README.md (run, config, what's in scope); README tools section notes the TS implementation;
ADR-011 short note on why one tool and how parity is enforced.

## Done when
Python and TS checks pass in CI, parity script green; status table and .claude/status.md
updated. Commit: "feat: TypeScript search_documents with parity check (ticket 15)".
```
