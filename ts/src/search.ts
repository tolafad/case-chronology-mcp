/**
 * Literal, case-insensitive line search (pure). A line-for-line port of
 * src/case_chronology/domain/search.py: parity_check.py fails if the two ever disagree.
 *
 * Python counts code points and JavaScript counts UTF-16 units, so lengths and slices here go
 * through Array.from (one element per code point). "Whitespace" is Python's str.isspace set,
 * not JavaScript's \s, for the same reason.
 */
import { CaseError } from "./errors.js";

export const SNIPPET_CHARS = 160;
const ELLIPSIS = "…";

// Python str.isspace() set: tab to CR, 0x1C-0x1F, space, 0x85, 0xA0, U+1680, U+2000-U+200A,
// U+2028, U+2029, U+202F, U+205F, U+3000. (JS's \s also has U+FEFF and lacks 0x1C-0x1F and 0x85.)
const WS = "\\t-\\r\\x1c-\\x20\\x85\\xa0\\u1680\\u2000-\\u200a\\u2028\\u2029\\u202f\\u205f\\u3000";
const WS_RUN = new RegExp(`[${WS}]+`, "u");
const WS_EDGES = new RegExp(`^[${WS}]+|[${WS}]+$`, "gu");

export interface LoadedText {
  docId: string;
  text: string;
}

export interface SearchHit {
  doc_id: string;
  snippet: string;
  line: string;
}

export interface SearchOutcome {
  results: SearchHit[];
  total_matches: number;
  truncated: boolean;
}

/** Length in code points (what Python's len() returns). */
export const cpLength = (s: string): number => Array.from(s).length;

export function snippet(rawLine: string, term: string): string {
  const line = rawLine.replace(WS_EDGES, "");
  const chars = Array.from(line);
  if (chars.length <= SNIPPET_CHARS) return line;
  const lowered = line.toLowerCase();
  const at = lowered.indexOf(term);
  const pos = at < 0 ? 0 : Array.from(lowered.slice(0, at)).length;
  const termLen = cpLength(term);
  // Math.floor, not "/ 2 | 0": Python's // floors, which differs for negative numbers.
  const start = Math.max(
    0,
    Math.min(pos - Math.floor((SNIPPET_CHARS - termLen) / 2), chars.length - SNIPPET_CHARS),
  );
  const end = start + SNIPPET_CHARS;
  return (
    (start > 0 ? ELLIPSIS : "") +
    chars.slice(start, end).join("") +
    (end < chars.length ? ELLIPSIS : "")
  );
}

export function search(docs: LoadedText[], query: string, maxResults: number): SearchOutcome {
  const terms = query
    .toLowerCase()
    .split(WS_RUN)
    .filter((t) => t.length > 0);
  if (terms.length === 0) {
    throw new CaseError("INVALID_INPUT", "query must contain at least one search term");
  }
  const first = terms[0] as string;
  const hits: SearchHit[] = [];
  // Array.prototype.sort is stable; doc ids are ASCII so code-unit order equals Python's.
  const ordered = [...docs].sort((a, b) => (a.docId < b.docId ? -1 : a.docId > b.docId ? 1 : 0));
  for (const doc of ordered) {
    const lines = doc.text.replace(/\r\n/g, "\n").replace(/\r/g, "\n").split("\n");
    lines.forEach((line, i) => {
      const lowered = line.toLowerCase();
      if (terms.every((t) => lowered.includes(t))) {
        hits.push({ doc_id: doc.docId, snippet: snippet(line, first), line: `L${i + 1}` });
      }
    });
  }
  return {
    results: hits.slice(0, maxResults),
    total_matches: hits.length,
    truncated: hits.length > maxResults,
  };
}
