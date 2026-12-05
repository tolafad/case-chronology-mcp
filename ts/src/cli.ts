/** `node dist/cli.js search "<query>" [max]` prints the tool's JSON result (used for parity). */
import { loadConfig } from "./config.js";
import { buildTool } from "./server.js";

function run(argv: string[]): number {
  const [command, query, max] = argv;
  if (command !== "search" || query === undefined) {
    console.error('usage: node dist/cli.js search "<query>" [max_results]');
    return 2;
  }
  const args: { query: string; max_results?: number } = { query };
  if (max !== undefined) args.max_results = Number(max);
  const out = buildTool(loadConfig()).call(args);
  process.stdout.write(out.text + "\n"); // the CLI's own output, not an MCP channel
  return out.isError ? 1 : 0;
}

process.exitCode = run(process.argv.slice(2));
