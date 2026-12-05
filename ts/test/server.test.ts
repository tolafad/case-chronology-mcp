import { spawnSync } from "node:child_process";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { InMemoryTransport } from "@modelcontextprotocol/sdk/inMemory.js";
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { buildServer } from "../src/server.js";
import { loadConfig } from "../src/config.js";

let dir: string;
beforeAll(() => {
  dir = mkdtempSync(path.join(tmpdir(), "case-ts-srv-"));
  writeFileSync(path.join(dir, "D01.txt"), "Kestrel invoice\n");
});
afterAll(() => rmSync(dir, { recursive: true, force: true }));

describe("MCP server", () => {
  it("lists the tool with the constrained schema and answers a call", async () => {
    const config = loadConfig({ CASE_ROOT: dir, CASE_AUDIT_LOG: path.join(dir, "..", "ts-audit.jsonl") });
    const [a, b] = InMemoryTransport.createLinkedPair();
    await buildServer(config).connect(a);
    const client = new Client({ name: "test", version: "0" });
    await client.connect(b);
    const { tools } = await client.listTools();
    expect(tools.map((t) => t.name)).toEqual(["search_documents"]);
    const props = (tools[0]?.inputSchema as { properties: Record<string, Record<string, unknown>> }).properties;
    expect(props["query"]).toMatchObject({ minLength: 1 });
    expect(props["max_results"]).toMatchObject({ minimum: 1, maximum: 50, default: 10 });
    const res = await client.callTool({ name: "search_documents", arguments: { query: "kestrel" } });
    const text = (res.content as { text: string }[])[0]?.text ?? "";
    expect(JSON.parse(text).total_matches).toBe(1);
    rmSync(path.join(dir, "..", "ts-audit.jsonl"), { force: true });
  });
});

describe("stdout discipline", () => {
  it("the CLI prints only the JSON result on stdout; diagnostics go to stderr", () => {
    const cli = path.resolve("dist", "cli.js");
    const run = spawnSync(process.execPath, [cli, "search", "kestrel"], {
      env: { ...process.env, CASE_ROOT: dir, CASE_AUDIT_LOG: path.join(dir, "audit.jsonl") },
      encoding: "utf-8",
    });
    expect(run.status).toBe(0);
    expect(JSON.parse(run.stdout).total_matches).toBe(1);
    expect(run.stdout.trim().split("\n")).toHaveLength(1);
  });

  it("the stdio server writes nothing to stdout before it is spoken to", () => {
    const entry = path.resolve("dist", "index.js");
    const run = spawnSync(process.execPath, [entry], {
      env: { ...process.env, CASE_ROOT: dir, CASE_AUDIT_LOG: path.join(dir, "audit.jsonl") },
      input: "", // stdin closes at once, so the server exits
      encoding: "utf-8",
    });
    expect(run.stdout).toBe("");
  });
});
