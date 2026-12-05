import { mkdirSync, mkdtempSync, readFileSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { AuditLog } from "../src/audit.js";
import { loadConfig } from "../src/config.js";
import { LocalStore } from "../src/store.js";
import { SearchTool } from "../src/tool.js";

let dir: string;
let root: string;
let auditFile: string;

beforeEach(() => {
  dir = mkdtempSync(path.join(tmpdir(), "case-ts-"));
  root = path.join(dir, "case");
  mkdirSync(root);
  auditFile = path.join(dir, "logs", "audit.jsonl");
});
afterEach(() => rmSync(dir, { recursive: true, force: true }));

const make = (env: Record<string, string> = {}) => {
  const config = loadConfig({ CASE_ROOT: root, CASE_AUDIT_LOG: auditFile, ...env });
  return new SearchTool(new LocalStore(config), new AuditLog(auditFile));
};
const audit = () =>
  readFileSync(auditFile, "utf-8").trim().split("\n").map((l) => JSON.parse(l) as Record<string, unknown>);

describe("search_documents tool", () => {
  it("returns the contract shape for a happy path", () => {
    writeFileSync(path.join(root, "D01.txt"), "Kestrel invoice\nother\n");
    writeFileSync(path.join(root, "D02.md"), "no match\n");
    const out = make().call({ query: "kestrel" });
    expect(out.isError).toBe(false);
    expect(JSON.parse(out.text)).toEqual({
      results: [{ doc_id: "D01", snippet: "Kestrel invoice", line: "L1" }],
      total_matches: 1,
      truncated: false,
    });
  });

  it.each([
    [{}],
    [{ query: "" }],
    [{ query: "x".repeat(201) }],
    [{ query: "x", max_results: 0 }],
    [{ query: "x", max_results: 51 }],
    [{ query: "x", max_results: 1.5 }],
    [{ query: 5 }],
  ])("rejects invalid input %j without an audit line", (args) => {
    const out = make().call(args);
    expect(out.isError).toBe(true);
    expect(out.text.startsWith("INVALID_INPUT: ")).toBe(true);
    expect(() => readFileSync(auditFile)).toThrow();
  });

  it("counts the 200-character limit in code points", () => {
    writeFileSync(path.join(root, "D01.txt"), "x\n");
    expect(make().call({ query: "😀".repeat(200) }).isError).toBe(false); // 400 UTF-16 units
    expect(make().call({ query: "😀".repeat(201) }).isError).toBe(true);
  });

  it("answers a whitespace-only query with INVALID_INPUT and audits the error", () => {
    const out = make().call({ query: "   " });
    expect(out.text).toBe("INVALID_INPUT: query must contain at least one search term");
    expect(audit()[0]).toMatchObject({ outcome: "error", error_code: "INVALID_INPUT", result_count: null });
  });

  it("writes one audit line with the Python schema and never the document text", () => {
    writeFileSync(path.join(root, "D01.txt"), "SECRET-BODY needle\n");
    make().call({ query: "needle " + "q".repeat(150) });
    make().call({ query: "needle" });
    const rows = audit();
    expect(rows).toHaveLength(2);
    expect(Object.keys(rows[1] as object)).toEqual([
      "ts", "tool", "client", "args", "outcome", "duration_ms", "result_count", "error_code",
    ]);
    expect(rows[1]).toMatchObject({ tool: "search_documents", client: "stdio", outcome: "ok", result_count: 1 });
    expect(String((rows[0] as { args: { query: string } }).args.query)).toMatch(/…\[truncated\]$/);
    expect(readFileSync(auditFile, "utf-8")).not.toContain("SECRET-BODY");
  });

  it("fails closed when the audit log cannot be written", () => {
    writeFileSync(path.join(root, "D01.txt"), "needle\n");
    mkdirSync(auditFile, { recursive: true }); // a directory where the file should be
    const out = make().call({ query: "needle" });
    expect(out).toEqual({ isError: true, text: "INTERNAL: audit log unavailable" });
  });

});

describe("store safety", () => {
  it("indexes only top-level .txt/.md files with valid ids, no hidden files", () => {
    writeFileSync(path.join(root, "D01.txt"), "needle\n");
    writeFileSync(path.join(root, ".hidden.txt"), "needle\n");
    writeFileSync(path.join(root, "bad name.txt"), "needle\n");
    writeFileSync(path.join(root, "D03.pdf"), "needle\n"); // PDF is out of scope here
    writeFileSync(path.join(root, "D04.TXT"), "needle\n");
    mkdirSync(path.join(root, "sub"));
    writeFileSync(path.join(root, "sub", "D05.txt"), "needle\n");
    expect(new LocalStore(loadConfig({ CASE_ROOT: root })).listIds()).toEqual(["D01", "D04"]);
  });

  it("refuses duplicate ids at startup", () => {
    writeFileSync(path.join(root, "D01.txt"), "a\n");
    writeFileSync(path.join(root, "D01.md"), "b\n");
    expect(() => new LocalStore(loadConfig({ CASE_ROOT: root }))).toThrow(/duplicate doc_id/);
  });

  it.each(["../x", "..\\x", "/etc/passwd", "a/b", "%2e%2e", "", "x".repeat(65)])(
    "rejects traversal-style id %j",
    (id) => {
      writeFileSync(path.join(root, "D01.txt"), "a\n");
      expect(() => new LocalStore(loadConfig({ CASE_ROOT: root })).get(id)).toThrow(/INVALID|doc_id|no document/i);
    },
  );

  it("skips a symlink pointing outside the case folder", (ctx) => {
    const outside = path.join(dir, "outside.txt");
    writeFileSync(outside, "needle\n");
    try {
      symlinkSync(outside, path.join(root, "D09.txt"));
    } catch {
      ctx.skip(); // Windows without symlink permission
      return;
    }
    expect(new LocalStore(loadConfig({ CASE_ROOT: root })).listIds()).toEqual([]);
  });

  it("refuses oversize files but still searches the others", () => {
    writeFileSync(path.join(root, "D01.txt"), "needle\n");
    writeFileSync(path.join(root, "D02.txt"), "needle " + "x".repeat(1024 * 1024 + 10));
    const tool = make({ CASE_MAX_FILE_MB: "1" });
    expect(JSON.parse(tool.call({ query: "needle" }).text).total_matches).toBe(1);
  });

  it("keeps a leading BOM like Python's utf-8 decoding", () => {
    writeFileSync(path.join(root, "D01.txt"), Buffer.concat([Buffer.from([0xef, 0xbb, 0xbf]), Buffer.from("x\n")]));
    expect(new LocalStore(loadConfig({ CASE_ROOT: root })).get("D01").text.charCodeAt(0)).toBe(0xfeff);
  });
});

describe("configuration", () => {
  it("requires an existing CASE_ROOT and never echoes the path", () => {
    expect(() => loadConfig({})).toThrow(/CASE_ROOT is required/);
    try {
      loadConfig({ CASE_ROOT: path.join(dir, "missing-folder") });
      throw new Error("should have thrown");
    } catch (err) {
      expect(String((err as Error).message)).not.toContain("missing-folder");
    }
  });

  it("validates CASE_MAX_FILE_MB", () => {
    for (const bad of ["0", "101", "x", "1.5"]) {
      expect(() => loadConfig({ CASE_ROOT: root, CASE_MAX_FILE_MB: bad })).toThrow(/CASE_MAX_FILE_MB/);
    }
  });
});
