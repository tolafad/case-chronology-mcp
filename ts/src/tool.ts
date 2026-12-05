/** The search_documents tool: validation, search, audit and error translation (no MCP types). */
import { z } from "zod";
import { AuditLog, cleanValue } from "./audit.js";
import { CaseError } from "./errors.js";
import { cpLength, search, type SearchOutcome } from "./search.js";
import { type LocalStore } from "./store.js";

/** Input contract, identical to the Python tool: query 1..200 characters, max_results 1..50. */
export const inputShape = {
  query: z
    .string()
    .min(1)
    // Python's max_length counts code points; z.string().max() would count UTF-16 units.
    .refine((s) => cpLength(s) <= 200, "query must be at most 200 characters")
    .describe("Words to find; all must match."),
  max_results: z.number().int().min(1).max(50).default(10).describe("Maximum hits to return."),
};
const inputSchema = z.object(inputShape);

export interface ToolText {
  isError: boolean;
  text: string;
}

export class SearchTool {
  constructor(
    private readonly store: LocalStore,
    private readonly audit: AuditLog,
  ) {}

  /** Run one call. Errors cross the boundary as `CODE: message`, never a path or stack trace. */
  call(rawArgs: unknown): ToolText {
    const parsed = inputSchema.safeParse(rawArgs);
    if (!parsed.success) {
      // Rejected before the tool runs, so (as in Python) there is no audit line.
      return { isError: true, text: `INVALID_INPUT: ${parsed.error.issues[0]?.message ?? "bad input"}` };
    }
    const { query, max_results } = parsed.data;
    const start = performance.now();
    let outcome: SearchOutcome | undefined;
    let failure: CaseError | undefined;
    try {
      outcome = this.run(query, max_results);
    } catch (err) {
      if (err instanceof CaseError) failure = err;
      else {
        console.error("unexpected error in search_documents"); // detail never reaches the client
        failure = new CaseError("INTERNAL", "unexpected error");
      }
    }
    try {
      this.audit.write({
        ts: AuditLog.now(),
        tool: "search_documents",
        client: "stdio",
        args: { query: cleanValue(query), max_results },
        outcome: failure ? "error" : "ok",
        duration_ms: Math.round(performance.now() - start),
        result_count: failure || !outcome ? null : outcome.results.length,
        error_code: failure ? failure.code : null,
      });
    } catch (err) {
      failure = err instanceof CaseError ? err : new CaseError("INTERNAL", "audit log unavailable");
      outcome = undefined; // fail closed: no audit line, no data
    }
    if (failure || !outcome) {
      const f = failure ?? new CaseError("INTERNAL", "unexpected error");
      return { isError: true, text: `${f.code}: ${f.message}` };
    }
    return { isError: false, text: JSON.stringify(outcome) };
  }

  private run(query: string, maxResults: number): SearchOutcome {
    const docs = [];
    for (const id of this.store.listIds()) {
      try {
        docs.push(this.store.get(id));
      } catch (err) {
        // One unreadable file must not hide hits in the others.
        console.error(`search skipped ${id}: ${err instanceof CaseError ? err.code : "error"}`);
      }
    }
    return search(docs, query, maxResults);
  }
}
