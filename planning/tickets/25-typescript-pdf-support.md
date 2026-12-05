Ticket 25: TypeScript version, PDF support first (lowest priority)

Read CLAUDE.md, `ts/README.md`, docs/adr/011-typescript-search-and-parity.md and `scripts/parity_check.py` first. Depends on Ticket 15. This is the lowest-priority ticket: do it only after the others, and stop at the end of the scope below.

## Goal
Make the TypeScript `search_documents` read PDFs as the Python server does, with identical tool name, parameters, result shape and error messages, and prove parity on the sample PDF.

## Scope
In scope:
- PDF text extraction in `ts/` with a maintained library.
- PDF line labels (`p1 L4`) and page handling exactly as in Python.
- Shared test fixtures and a parity test covering the sample PDF.
- Extending `scripts/parity_check.py` and CI.
- A written list of the next tools to port, in order (a document in the ticket's deliverables, not code).

Out of scope: porting any other tool (list them only), any change to the Python behaviour, OCR of scanned PDFs, encrypted PDFs beyond failing safely, HTTP transport in TypeScript.

## Before writing code
1. Look at how Python does it: `infra/document_loader.py` (pypdf `extract_text()` per page, empty string when a page has no text), `domain/search.py` (`p{page} L{line}` labels, page order) and how `D05_bank_transfer_note.pdf` extracts. Extract its text with Python and keep that as the reference.
2. Compare maintained JavaScript PDF text libraries (for example `pdfjs-dist`, `unpdf`, `pdf-parse`, `pdf2json`): last release date, maintenance status, licence, download size, whether they run in Node 22 without native build steps, security record (`npm audit`, known advisories), and above all whether their text output for the sample PDF matches pypdf's closely enough. Matching is the hard part: libraries differ in line breaks, spacing and ligatures. Run the candidates on the sample PDF and show me the actual differences. Check the library's current documentation and release notes; do not rely on memory.
3. Show me a short plan (library choice and why, how page and line splitting will match pypdf, how differences will be handled, fixtures, tests, CI) and wait for my OK. If no library can match pypdf on the sample PDF without brittle post-processing, say so and propose the least bad option (for example normalising whitespace identically on both sides) instead of pressing on.

## Requirements
- **Contract.** `search_documents(query 1..200, max_results 1..50 = 10)` unchanged. PDF results use line labels `p1 L4` like Python; text and markdown results keep `L12`. Result shape `{results: [{doc_id, snippet, line}], total_matches, truncated}`. Ordering, snippet rules and error messages (`CODE: message`, no paths) identical to the Python server.
- **Safety rules unchanged.** Same doc-id regex, top-level files only, no hidden files, no symlinks, realpath inside the root, size limit applied before parsing, nothing on stdout except the protocol, one audit line per call, never document text in the audit log or in logs. A corrupt, encrypted or unparseable PDF yields the same safe outcome as in Python (the document is skipped by search with a log line on stderr that has no text or path); the process never crashes and never leaks parser error text or paths to the client.
- **No network, no scripts.** The PDF library must not fetch anything or run code from the PDF; disable features that could (fonts from URLs, JavaScript, XFA) where the library offers that. No new native build steps.
- **Dependencies.** Pin the exact version in `package.json`, commit `package-lock.json`, keep `npm audit --omit=dev` clean. State the licence in `ts/README.md`.
- **Parity.** Extend `scripts/parity_check.py` so the TypeScript side includes PDFs and the Python side no longer filters them out; keep the existing 15 queries (their results will include PDF hits now) and add at least five queries aimed at the PDF (words from D05, a multi-word query, a query that spans a page break if the sample PDF has more than one page, a miss, and one with Unicode). If a query only works on one side, that is a parity bug to fix or document in ADR-011, not to hide.
- **Shared fixtures.** Put the PDF fixtures and the expected extracted lines in one place both test suites read (for example `tests/fixtures/pdf/` with the PDFs and a JSON of expected `{doc_id, line_label, text}` rows produced by a script from the Python side, never hand-edited). Add a pytest test that the Python extraction equals the JSON and a vitest test that the TypeScript extraction equals the same JSON. Include a tiny generated multi-page PDF (the repo already has `scripts/make_sample_pdf.py`; extend it or add a sibling script) and a deliberately corrupt PDF.
- **Next tools list.** Write `ts/NEXT.md` (or a section in `ts/README.md`) listing the remaining tools in the order to port them with a one-line reason each: `list_documents`, `read_document`, `extract_events` and its parsers (dates, amounts, actors; the largest), `build_chronology` (matcher, depends on extraction), `person_timeline`, `export_chronology_docx`. Mark which need a parity script of their own. Do not build any of them.

## Tests
- vitest: PDF extraction equals the shared expected rows; page labels `p1 L4` and `p2 L1` on the generated multi-page PDF; a corrupt PDF is skipped safely while other documents still search; an oversize PDF is refused before parsing; PDF text never appears in the audit log; the CLI prints only JSON on stdout for a PDF hit.
- pytest: the shared-fixture test, and `scripts/parity_check.py` runs green locally (15 original queries plus the new PDF ones).
- CI: the existing `typescript` job already builds and runs the parity script; make sure it now covers PDFs and stays under a couple of minutes. `npm audit --omit=dev` stays in it.
- All existing Python tests, TypeScript tests and evals stay green.

## Manual check / evidence
Run `node ts/dist/cli.js search "<a phrase from D05>"` and the Python search for the same phrase and compare by eye; save both outputs to `evidence/ticket-25-parity.txt`. Run the parity script and save its output tail to the same file.

## Docs
- `ts/README.md`: PDF support now in scope, the library, its licence and version, remaining limits (no OCR, no encrypted PDFs).
- ADR-011: amend (dated) to say PDFs are supported, the library chosen and why, and any known text-extraction differences handled.
- README tools note and the status table (row 25); `.claude/status.md`.

## Done when
`uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src`, the evals, `npm run lint`, `npm test`, `npm audit --omit=dev` and `uv run python scripts/parity_check.py` are green. Commit locally with "T25: TypeScript PDF support with parity check". Do NOT push. Summarise what changed, the test results and anything you were unsure about.
