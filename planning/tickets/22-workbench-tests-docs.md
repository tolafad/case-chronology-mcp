Ticket 22: Workbench tests and docs

Read CLAUDE.md first and follow its rules. Depends on Tickets 18, 19, 20 and 21 (all Workbench features exist). No product behaviour changes here; if a test exposes a bug, stop and tell me before fixing anything that changes behaviour.

## Goal
Prove the Workbench works end to end in a real browser, document it for a stranger, and capture the evidence and a short demo script, with conflict detection as the highlight.

## Scope
In scope:
- A Playwright smoke test against the sample case.
- README "Workbench" section with architecture, run instructions and a screenshot.
- `docs/demo-script.md`, a 2–3 minute walkthrough.
- Evidence screenshots in `evidence/ticket-22-*.png`.
- A CI job for the browser test if it can run reliably there.

Out of scope: new features, a test framework other than Playwright for the browser flow, load or visual-regression testing, a recorded demo video, sending anything to the Anthropic API (the Ask panel is not part of the smoke test).

## Before writing code
1. Check how Playwright is best added to this project: the Python package (`playwright` as a dev dependency with `playwright install chromium`) versus the Node package already used in `ts/`. Prefer Python (`pytest-playwright`) so the test lives with the other Workbench tests; say why if you choose otherwise. Read the installed version's docs; do not rely on memory.
2. Decide how the test starts the app: a fixture that runs `uvicorn workbench.app:app` on `127.0.0.1` with a free port, `CASE_ROOT` set to `sample_case/` and `CASE_AUDIT_LOG` in a temp folder, waits for `/health`, and stops it afterwards. No fixed port, no dependence on a developer's environment variables (clear `CASE_*` and `ANTHROPIC_*`).
3. Check which `data-testid` attributes Ticket 19 left (conflict rows, citation buttons, panel, flagged box) and list any that are missing.
4. Show me a short plan (test list, fixtures, CI job, docs outline, screenshot list) and wait for my OK.

## Requirements
- **Browser test** (`tests/workbench/test_ui_smoke.py`, marked so it can be skipped when no browser is installed and run explicitly in CI), headless Chromium against the real app and the sample case:
  - the page loads with no console errors and no network request leaves `127.0.0.1`;
  - the "Draft — requires lawyer review" banner is visible, before and after building;
  - pressing "Build chronology" shows both conflicts (D05 vs D06, D13 vs D14), each with every version and its sources;
  - D07 shows "Undated" and D08 shows "Ambiguous date";
  - clicking the D05 citation opens the side panel with the cited quote highlighted; Esc closes it and focus returns to the citation;
  - D12 appears under "Flagged content" as quoted data, and the injected instruction is not acted on (for example no entry is dated with the injected date);
  - the CSP header is present on `/`.
- Stable selectors only (`data-testid`, roles, labels), no sleeps; use Playwright's auto-waiting and explicit expectations.
- The test never needs an API key and never calls the Ask endpoint.
- **CI.** Add a Workbench browser job (Ubuntu) that installs Chromium and runs the smoke test, only if it is reliable in about a minute; otherwise document how to run it locally and keep it out of CI, and say so. Existing jobs stay as they are.
- **README "Workbench" section** (replace or extend the Ticket 17 to 21 notes into one coherent section): what it is and who it is for; architecture (page → FastAPI → MCP client → stdio server), why it reuses the server over stdio (one audit log, one set of rules); how to run it on Windows (PowerShell) and bash with the required env vars; the Ask panel's API key and the synthetic-data-only warning; what it will not do (no editing, no storing matters, local only); one screenshot with alt text.
- **`docs/demo-script.md`**: a 2–3 minute walkthrough in numbered steps with what to say and what the audience sees. The highlight is conflict detection: build the chronology, point at the T2 (D05 vs D06 transfer date) and T8 (D13 vs D14 resignation date) conflicts, show every version side by side with its citation, click through to the quote, and say that the tool never picks a side. Then undated D07, ambiguous D08, the flagged D12 injection, the Word export and the audit view. State the setup in two or three lines and a fallback if the Ask panel is not used (it need not be shown). Add a "What not to claim" list (not legal advice, one synthetic case, rule-based extraction).
- **Evidence.** Save screenshots to `evidence/ticket-22-chronology.png`, `evidence/ticket-22-conflict.png`, `evidence/ticket-22-citation-panel.png` and `evidence/ticket-22-flagged.png` (sample data only, no personal data, no keys). If the screenshots are produced by a script (preferred, so they can be regenerated), put it in `scripts/` and reference it; never hand-edit evidence.
- Links and referenced evidence files pass `scripts/check_docs.py`; add the new docs to its checks if needed.

## Tests
- The Playwright test above, plus a plain-pytest check that `docs/demo-script.md` exists, mentions both conflicts (T2 and T8) and links to files that exist.
- `scripts/check_docs.py` stays green; the README sync markers stay intact.
- All existing tests and evals stay green; the browser test is skipped cleanly (not failed) when no browser is installed.

## Manual check / evidence
Run the demo script yourself, start to finish, on the sample case, in under three minutes, and note any step that does not match what the page shows (fix the script, not the page). Confirm the screenshots match the current UI.

## Docs
- README Workbench section and the status table; `.claude/status.md`.
- `docs/demo-script.md` as above; link it from the README documentation list.
- `docs/decisions.md` entry only if a real decision was made (for example Python versus Node Playwright).

## Done when
`uv run pytest` (browser test passing, or skipped only for a missing browser), `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src`, `uv run python scripts/check_docs.py` and the evals are green; evidence and docs are in place. Commit locally with "T22: workbench browser test, README and demo script". Do NOT push. Summarise what changed, the test results and anything you were unsure about.
