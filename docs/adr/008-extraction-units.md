# ADR-008: Extraction units — record blocks and prose paragraphs

- **Status:** Accepted
- **Date:** 2026-12-03

## Context
The original design extracted one event per sentence containing a date. The sample case shows why
that fails for structured documents: in the D05 payment advice, `Execution date: 14/03/2024` sits on a
different line from `Amount: GBP 2,400,000.00` and `Beneficiary: Kestrel Trading Ltd (BVI)`. Email and
memo headers, bank notes (D09, D10) and the registry note (D14) have the same shape. A sentence-level
event from these documents has a date but no amount and no parties, so it can't be matched.

## Decision
1. **Normalise** text (remove markdown emphasis such as `**`), keeping line numbers. Quotes and
   citation checks use the normalised text.
2. **Record blocks:** runs of two or more `Label: value` lines. The date's *label* sets the type:
   `Date of meeting` → MEETING; `Execution date` / `Payment date` / `Value date` → TRANSFER;
   email/memo `Date`, `Received`, `Filed` → COMMUNICATION; other → OTHER. Amount from the `Amount`
   line; parties from all values. Emails: From = sender, To/Cc = recipients; no `Date` → UNDATED.
3. **Prose paragraphs** (blank-line separated): each explicit date creates an event; quote = the
   sentence containing the date; type from a keyword lexicon with priority
   CORPORATE_CHANGE > MEETING > TRANSFER > AGREEMENT > COMMUNICATION > OTHER; actors and amount from the
   whole paragraph; email body events also carry the email's sender and recipients as context.
4. **Relative dates** are never resolved in v1; they become `undated_mentions`.
5. **Within-document dedupe** of identical (type, date, amount) events (D05 has both an execution and
   a value date of 14/03/2024).
6. **Qualifiers** such as "on or around" are kept in `raw` and set `approximate=True` on `EventDate`.

## Consequences
- D05, D09, D10 and D14 produce events with amount and parties, so ADR-007's rules can work.
- A PDF page with no blank lines is handled because record detection is line-based.
- The label vocabulary is small and English-only; unknown labels give OTHER. Documented as a limitation.
- Adds `approximate: bool = False` to `EventDate` (a model change, not a tool-signature change).

## Amendment (2026-12-05): first person in witness statements
A document with a `Witness:` line naming someone in the cast gives "I" a referent. In prose, a
dated sentence containing "I" adds that person to the event: as `actor` when "I" comes before the
event keyword ("I sent him an email"), otherwise `mentioned`. A communication by the declarant is
described as e.g. "Email by Tomasz Wren". Without a `Witness:` line, or with a name outside the
cast, "I" is left unresolved: nobody is invented. Known limit: it is a word-order heuristic, so
"I was told about the payment" also credits the declarant as the actor.
