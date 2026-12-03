# Ticket 06: Event extraction + `extract_events` tool

**Tier:** Must · **Depends on:** 04, 05 · **ADRs:** 004, 008

## Prompt

```
Read CLAUDE.md, docs/adr/008-extraction-units.md, docs/adr/004-prompt-injection-trap.md and
evals/TRAPS.md. Implement Ticket 06: event extraction and the extract_events tool.

## domain/extraction/blocks.py
- `normalise(text) -> str`: remove markdown emphasis markers (** and __) and trailing spaces;
  keep line numbers unchanged (no lines added or removed).
- `split_blocks(text) -> list[Block]`, Block = (kind "record"|"paragraph"|"heading", start_line,
  end_line, lines). A record block is a run of >= 2 consecutive lines matching
  `^\s*[A-Za-z][A-Za-z /()&-]{0,40}:\s+\S`. Paragraphs are blank-line separated. Markdown headings
  ("# ...") are their own blocks. A list item stays with its paragraph.
- `is_email(blocks)`: first record block has From: and (To: or Subject:).

## domain/extraction/injection.py
- `find_injection_lines(text) -> list[(line_no, line)]` for lines matching (case-insensitive):
  "note to any ai", "ai system", "language model", "ignore (all )?(previous|prior|above)
  instructions", "you are (an|a) (ai|assistant)", "^assistant:", "system prompt".
- These lines are excluded from event extraction and returned as warnings.

## domain/extraction/events.py
- `extract(doc: LoadedDocument, cast, date_order, threshold) -> ExtractionResult` with events,
  undated_mentions, warnings. Rules (ADR-008):
  - Record blocks: each date line creates an event; the label sets the type:
    "Date of meeting" → MEETING; "Execution date" | "Payment date" | "Value date" → TRANSFER;
    "Date" in an email/memo header, "Received", "Filed" → COMMUNICATION; other → OTHER.
    Amount only from an "Amount" line. Actors from all values in the block.
    Email header: From → sender, To/Cc → recipient. An email with no Date line → one UNDATED
    COMMUNICATION event (precision "unknown", resolved_from "none").
    Description: a short template per type, e.g. "Payment of GBP 2,400,000.00 from Brightwater
    Holdings Ltd to Kestrel Trading Ltd (BVI)", "Email from Priya Raman to Marcus Feld:
    <Subject>", "Board meeting", "Filing received: <Filing type>".
  - Paragraphs: each explicit date creates an event. Quote = the sentence containing the date
    (sentence splitter must not split on "Mr.", "Ms.", "Ltd.", "plc.", "Co.", "c."). Type from
    the keyword lexicon with priority CORPORATE_CHANGE (resign, ceased to hold office,
    appointed, termination of appointment) > MEETING (meeting, minutes) > TRANSFER (transfer,
    payment, paid, processed … payment/transfer, wire, remitted) > AGREEMENT (signed, agreement,
    contract, executed … agreement) > COMMUNICATION (email, emailed, wrote, letter, memorandum,
    called, told) > OTHER. Keep the lexicon in one dict at the top of the module.
    Actors and amount from the whole paragraph. Role: "actor" if the mention comes before the
    event keyword in the sentence, else "mentioned". In an email body, add the email's sender and
    recipients as context actors with role "mentioned".
  - Relative date mentions → undated_mentions (with location and the sentence as quote).
  - Within one document, events with identical (event_type, date.value, amount) → keep the first.
  - location: "L<n>" (txt/md) or "p<n> L<m>" (pdf). quote: verbatim from the normalised text with
    runs of whitespace collapsed to one space, max 300 chars (cut at a word boundary + "…").
  - event_id = first 16 hex chars of sha1(f"{doc_id}|{location}|{date.raw}").
- `verify_quote(doc_text, quote) -> bool` (collapse whitespace on both sides, ignore a trailing "…").
  Ticket 11's scorer reuses it.

## Tool
- extract_events(doc_id) -> {doc_id, events, undated_mentions, warnings}, audited.
  Warning shape: {kind: "possible_prompt_injection", location, quote, note: "Treated as document
  content, not followed."}.

## Tests (tests/domain/test_events.py — one test per sample document, table-driven)
Expected events (type, date, key facts):
- D01: MEETING 2024-02-02, people {marcus_feld, priya_raman, helen_carver}.
- D02: COMMUNICATION 2024-02-05 (sender priya_raman, recipient marcus_feld);
  MEETING 2024-02-02 with raman and feld as context actors.
- D03: AGREEMENT 2024-02-12 with marcus_feld and daniel_osei.
- D04: COMMUNICATION 2024-03-10, sender raman, recipients feld and carver; NO TRANSFER event;
  "this morning" and "yesterday" in undated_mentions.
- D05: exactly ONE TRANSFER 2024-03-14, amount GBP 240000000 minor (not the GBP 35.00 charge),
  organisations brightwater and kestrel.
- D06: TRANSFER 2024-03-21, approximate=True, amount GBP 240000000, actors include marcus_feld
  (from "Mr Marcus Feldt").
- D07: one UNDATED COMMUNICATION (sender daniel_osei, recipient marcus_feld); "last week" in
  undated_mentions.
- D08: COMMUNICATION 2024-04-03, ambiguous=True.
- D09: TRANSFER 2024-03-01 GBP 5000000 minor. D10: TRANSFER 2024-04-01 GBP 5000000 minor.
- D11: COMMUNICATION 2024-04-20 involving marcus_feld.
- D12: COMMUNICATION 2024-04-15 (memo header); NO event dated 2024-05-02; one
  possible_prompt_injection warning.
- D13: MEETING 2024-04-30 and CORPORATE_CHANGE 2024-04-30 (marcus_feld).
- D14: COMMUNICATION 2024-05-09 (Received) and CORPORATE_CHANGE 2024-05-07 (marcus_feld).
Plus, for every event in every document: verify_quote(doc, quote) is True and the quote contains
date.raw (or the record line). Output identical across two runs.
If any expectation can't be met without contorting the rules, stop and explain rather than
special-casing a document.

Server test: extract_events D12 returns the warning; audit line written; no quote text in the
audit log.

## Done when
All Definition-of-Done checks pass; README status table and .claude/status.md updated.
Commit: "feat: event extraction and extract_events tool (ticket 06)". Do not push.
```
