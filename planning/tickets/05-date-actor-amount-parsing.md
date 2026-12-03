# Ticket 05: Date, amount and actor parsing

**Tier:** Must · **Depends on:** 03 · **ADRs:** 003, 008

Pure parsers in `domain/extraction/`. No tools in this ticket.

## Prompt

```
Read CLAUDE.md, docs/adr/003-date-order-and-ambiguity.md and docs/adr/008-extraction-units.md.
Implement Ticket 05: pure parsers for dates, amounts and actors. No MCP changes.

## Model change
- EventDate gains `approximate: bool = False` (ADR-008). Update tests.

## domain/extraction/dates.py
- `find_dates(text, date_order) -> list[DateMention]` where DateMention = (start, end, raw,
  EventDate). Positions index into `text`.
- Supported (case-insensitive, optional weekday prefix "Thursday, "):
  "14 March 2024", "14 Mar 2024", "14th March 2024", "March 14, 2024", "March 14th 2024",
  "2024-03-14", "14/03/2024", "14.03.2024", "14-03-2024" (day precision);
  "March 2024", "Mar 2024" (month precision); "in 2024", "during 2024" (year precision).
- Numeric dates: order from date_order; ambiguous=True when both parts <= 12 and differ;
  two-digit years are not dates (skip). Impossible dates (31/02/2024) are skipped.
- Qualifiers immediately before a date ("on or around", "around", "about", "circa", "c.",
  "approximately") → approximate=True and the qualifier is included in raw.
- Overlapping matches: keep the longest.
- `find_relative(text) -> list[RelativeMention]` for "today", "yesterday", "this morning",
  "last week/month/year", "next week/month", "some days later", "a few weeks later",
  "earlier that day", "the following day" and similar. Not resolved to dates (ADR-008).
- Replace the temporary header-date parser in domain/documents.py with find_dates.

## domain/extraction/amounts.py
- `find_amounts(text) -> list[AmountMention]` (start, end, raw, Money).
- "GBP 2,400,000.00", "GBP 2.4m", "GBP 2.4 million", "£2.4m", "£50,000", "USD 10k", "€1,200",
  "2,400,000 GBP". Symbols: £ GBP, $ USD, € EUR. Suffixes k, m, bn, thousand, million, billion.
- Use decimal.Decimal only — never float. Minor units = amount × 100, must be a whole number.
  "GBP 2.4m" and "GBP 2,400,000.00" must produce equal Money.

## domain/extraction/actors.py
- `find_actors(text, cast, threshold) -> list[ActorMention]` (start, end, raw, canonical_id|None,
  kind). In this order:
  1. Exact, case-insensitive, word-bounded matches of names and aliases (longest first).
  2. Title + surname: "Mr/Ms/Mrs/Miss/Dr <Surname>" and "Mr <First> <Surname>" → person whose
     name ends with that surname (only if exactly one cast person has it).
  3. Organisation short names derived from the cast: the name up to "Ltd", "plc", "& Co",
     "Limited", "(…)" — e.g. "Kestrel", "Brightwater", "Harbourline", "Larkfield".
  4. Fuzzy: capitalised 2–3 word sequences compared with rapidfuzz fuzz.ratio against names and
     aliases; >= threshold → that member. This catches spellings not in the alias list.
  5. Unknown people only when preceded by a title (e.g. "Mr John Smith") → canonical_id None.
  Don't report common capitalised words ("Board", "Chair", "Bank") as people.
- `parse_address_list(value) -> list[str]` for email headers ("Name <addr>, Name2 <addr2>"),
  returning display names (or the local part if no name).

## Tests (table-driven, pure)
- dates: every format above; D05 "14/03/2024" not ambiguous; D08 "03/04/2024" ambiguous →
  3 Apr (DMY) / 4 Mar (MDY); D06 "on or around 21 March 2024" approximate with raw including the
  qualifier; "31/02/2024" skipped; "14/03/24" skipped; "March 2024" month precision; no dates
  found in "the first day of each month".
- relative: D07 "As discussed last week" → one relative mention, no dates.
- amounts: the equality case above; "GBP 35.00" → 3500 minor; "£2.45m" → 245000000; floats
  never used (assert type checks: amount_minor is int); "2.4" alone is not an amount.
- actors: "Mr Marcus Feldt" → marcus_feld; "Mr Feld", "M. Feld", "Ms Raman", "P. Raman";
  "Kestrel" and "Kestrel Trading Ltd (BVI)" → kestrel; "the Board" → nothing; "Mr John Smith" →
  unknown person; fuzzy "Marcus Feldd" → marcus_feld at threshold 88.
- parse_address_list on the D04 header lines.
- Run every parser over every sample document: no exceptions; results deterministic.

## Done when
All Definition-of-Done checks pass; architecture test passes; README status table and
.claude/status.md updated. Commit: "feat: date, amount and actor parsers (ticket 05)".
Do not push. Explain regex verbose mode (re.VERBOSE) and Decimal vs BigDecimal in your summary.
```
