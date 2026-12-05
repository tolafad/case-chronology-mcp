/** MCP stdio server exposing search_documents. stdout carries only the protocol. */
import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { AuditLog } from "./audit.js";
import { loadConfig, type Config } from "./config.js";
import { LocalStore } from "./store.js";
import { inputShape, SearchTool } from "./tool.js";

export function buildTool(config: Config): SearchTool {
  return new SearchTool(new LocalStore(config), new AuditLog(config.auditLog));
}

export function buildServer(config: Config): McpServer {
  const tool = buildTool(config);
  const server = new McpServer({ name: "case-chronology-ts", version: "0.1.0" });
  server.registerTool(
    "search_documents",
    {
      description:
        "Find lines containing every word of the query (literal, case-insensitive) in all " +
        "documents. Use this to locate where a name, amount or phrase appears. Returns " +
        '{results: [{doc_id, snippet, line}], total_matches, truncated}; `line` is like "L12". ' +
        "TypeScript version: .txt and .md only.",
      inputSchema: inputShape,
    },
    (args) => {
      const out = tool.call(args);
      return { isError: out.isError, content: [{ type: "text" as const, text: out.text }] };
    },
  );
  return server;
}

export async function main(): Promise<void> {
  const server = buildServer(loadConfig());
  await server.connect(new StdioServerTransport());
}
