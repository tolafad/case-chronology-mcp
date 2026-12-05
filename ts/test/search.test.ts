import { describe, expect, it } from "vitest";
import { CaseError } from "../src/errors.js";
import { search, snippet } from "../src/search.js";

const doc = (docId: string, text: string) => ({ docId, text });

// These mirror tests/domain/test_search.py case for case.
describe("search", () => {
  it("requires all terms, case-insensitively", () => {
    const out = search([doc("A", "Kestrel invoice missing\nKestrel only\nINVOICE only")], "kestrel INVOICE", 10);
    expect(out.results).toEqual([{ doc_id: "A", snippet: "Kestrel invoice missing", line: "L1" }]);
  });

  it("treats terms as literals, not regular expressions", () => {
    const d = doc("A", "price (GBP) .* here\nplain line");
    expect(search([d], ".*", 10).results.map((h) => h.line)).toEqual(["L1"]);
    expect(search([d], "(", 10).results.map((h) => h.line)).toEqual(["L1"]);
  });

  it("sorts by document then line", () => {
    const out = search([doc("B", "x\nfoo"), doc("A", "foo\nbar\nfoo")], "foo", 10);
    expect(out.results.map((h) => [h.doc_id, h.line])).toEqual([["A", "L1"], ["A", "L3"], ["B", "L2"]]);
  });

  it("caps results and reports truncation", () => {
    const d = doc("A", Array(5).fill("hit").join("\n"));
    const out = search([d], "hit", 2);
    expect([out.results.length, out.total_matches, out.truncated]).toEqual([2, 5, true]);
    expect(search([d], "hit", 5).truncated).toBe(false);
  });

  it("normalises CRLF and CR line endings", () => {
    expect(search([doc("A", "a\r\nfoo\rfoo")], "foo", 10).results.map((h) => h.line)).toEqual(["L2", "L3"]);
  });

  it("rejects a blank query", () => {
    expect(() => search([], "   ", 10)).toThrow(CaseError);
  });

  it("splits on Python's whitespace set (U+3000 is a separator)", () => {
    const wide = "foo" + String.fromCharCode(0x3000) + "bar";
    expect(search([doc("A", "foo bar")], wide, 10).total_matches).toBe(1);
  });
});

describe("snippet", () => {
  it("centres a long line with ellipses", () => {
    const line = "a".repeat(300) + " NEEDLE " + "b".repeat(300);
    const s = snippet(line, "needle");
    expect(s).toContain("NEEDLE");
    expect(s.startsWith("…") && s.endsWith("…")).toBe(true);
    expect(Array.from(s).length).toBeLessThanOrEqual(162);
  });

  it("has no leading ellipsis when the match is at the start", () => {
    const s = snippet("needle " + "b".repeat(400), "needle");
    expect(s.startsWith("…")).toBe(false);
    expect(s.endsWith("…")).toBe(true);
  });

  it("counts code points, not UTF-16 units", () => {
    const s = snippet("😀".repeat(200), "😀"); // 200 code points, 400 UTF-16 units
    expect(Array.from(s).length).toBe(161); // 160 + trailing ellipsis
  });

  it("returns short lines whole, trimmed", () => {
    expect(snippet("  short line  ", "short")).toBe("short line");
  });
});
