/** Append-only JSON-lines audit log with the same record schema as the Python server. */
import { appendFileSync, mkdirSync } from "node:fs";
import path from "node:path";
import { CaseError } from "./errors.js";

const MAX_STR = 100;

export interface AuditRecord {
  ts: string;
  tool: string;
  client: string;
  args: Record<string, string | number | boolean | null>;
  outcome: "ok" | "error";
  duration_ms: number;
  result_count: number | null;
  error_code: string | null;
}

/** Long strings are cut at 100 code points, like the Python sanitiser. */
export function cleanValue<T>(value: T): T | string {
  if (typeof value !== "string") return value;
  const chars = Array.from(value);
  return chars.length <= MAX_STR ? value : chars.slice(0, MAX_STR).join("") + "…[truncated]";
}

export class AuditLog {
  constructor(private readonly file: string) {}

  /** ISO-8601 UTC with a +00:00 offset, as Python's isoformat() prints. */
  static now(): string {
    return new Date().toISOString().replace("Z", "+00:00");
  }

  /** Fails closed: a write error becomes INTERNAL "audit log unavailable". */
  write(record: AuditRecord): void {
    try {
      mkdirSync(path.dirname(this.file), { recursive: true });
      appendFileSync(this.file, JSON.stringify(record) + "\n", "utf-8");
    } catch {
      console.error("audit write failed"); // stderr only; stdout is the protocol channel
      throw new CaseError("INTERNAL", "audit log unavailable");
    }
  }
}
