# ADR-011: One TypeScript tool, and parity enforced by a script

- **Status:** Accepted
- **Date:** 2026-12-05

## Context
The role asks for TypeScript as well as Python. Re-implementing the whole server would double the
surface to maintain and audit without showing anything new. One tool shows the MCP TypeScript SDK,
zod schemas and the same safety rules; the risk of two implementations is that they drift apart.

## Decision
- `ts/` implements **only `search_documents`**, over `.txt` and `.md` (PDF text extraction is out of
  scope: it would need a PDF library and its own parity work). It is the best candidate: pure logic,
  a precise contract, and the safety rules (id regex, no symlinks, realpath inside the root, size
  limit, audit lines, nothing on stdout) are all exercised.
- It is a port, not a wrapper: `ts/src/search.ts` follows `domain/search.py` line for line. Where
  JavaScript differs from Python the port follows Python: lengths and slices count code points
  (not UTF-16 units), whitespace is Python's `str.isspace` set, a leading BOM is kept, `Math.floor`
  stands in for `//`.
- **Parity is enforced, not hoped for.** `scripts/parity_check.py` runs 15 fixed queries (regex
  characters, unicode, extra whitespace, a blank query, an empty result, different limits) through
  the TypeScript CLI and the Python domain search over the sample case's `.txt`/`.md` files and
  compares the parsed JSON. Any difference fails CI with both answers printed. It also fails if
  nothing matched at all, so two empty answers cannot pass.
- CI has a separate job (Node 20, `npm ci`, lint, build, vitest, `npm audit`, then the parity script).

## Consequences
- The TypeScript and Python search can only diverge for inputs the 15 queries do not cover; the list
  is the place to add a query when a difference is found.
- Known, documented differences: input-validation messages come from zod (Python: pydantic); the audit
  `ts` has millisecond rather than microsecond precision; the TS server has no HTTP transport,
  prompt, resource or other tools.
- A second toolchain (Node, npm) to keep patched: `npm audit` runs in CI and versions are pinned in
  `package.json` with `package-lock.json` committed.
