import { statSync } from "node:fs";
import { realpathSync } from "node:fs";
import path from "node:path";
import { CaseError } from "./errors.js";

export interface Config {
  /** Resolved, existing case folder. */
  root: string;
  maxBytes: number;
  auditLog: string;
}

/** Reads the same CASE_* variables as the Python server (only the ones this tool needs). */
export function loadConfig(env: NodeJS.ProcessEnv = process.env): Config {
  const rawRoot = env["CASE_ROOT"];
  if (!rawRoot) throw new CaseError("INTERNAL", "CASE_ROOT is required");
  let root: string;
  try {
    if (!statSync(rawRoot).isDirectory()) throw new Error("not a directory");
    root = realpathSync(rawRoot);
  } catch {
    // The path is not echoed: it can reach the client.
    throw new CaseError("INTERNAL", "root must be an existing directory");
  }
  const mb = Number(env["CASE_MAX_FILE_MB"] ?? "10");
  if (!Number.isInteger(mb) || mb < 1 || mb > 100) {
    throw new CaseError("INTERNAL", "CASE_MAX_FILE_MB must be an integer from 1 to 100");
  }
  const auditLog = env["CASE_AUDIT_LOG"] ?? path.join("logs", "audit.jsonl");
  return { root, maxBytes: mb * 1024 * 1024, auditLog };
}
