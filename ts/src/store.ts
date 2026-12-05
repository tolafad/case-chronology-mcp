/** Local-folder document store for .txt and .md files (PDF is out of scope in the TS version). */
import { lstatSync, readdirSync, readFileSync, realpathSync } from "node:fs";
import path from "node:path";
import { type Config } from "./config.js";
import { CaseError } from "./errors.js";
import { type LoadedText } from "./search.js";

const SUFFIXES = new Set([".txt", ".md"]);
export const DOC_ID = /^[A-Za-z0-9_-]{1,64}$/;

export class LocalStore {
  private readonly index = new Map<string, string>(); // doc_id -> file name

  constructor(private readonly config: Config) {
    this.buildIndex();
  }

  private insideRoot(file: string): boolean {
    try {
      const rel = path.relative(this.config.root, realpathSync(file));
      return rel !== "" && !rel.startsWith("..") && !path.isAbsolute(rel);
    } catch {
      return false;
    }
  }

  /** Top-level files only; no hidden files, no symlinks (lstat does not follow them). */
  private isServable(file: string): boolean {
    try {
      const st = lstatSync(file);
      return st.isFile() && !st.isSymbolicLink() && this.insideRoot(file);
    } catch {
      return false;
    }
  }

  private buildIndex(): void {
    for (const name of readdirSync(this.config.root).sort()) {
      const ext = path.extname(name).toLowerCase();
      if (name.startsWith(".") || !SUFFIXES.has(ext)) continue;
      if (!this.isServable(path.join(this.config.root, name))) continue;
      const docId = name.slice(0, name.length - path.extname(name).length);
      if (!DOC_ID.test(docId)) continue; // Python logs and skips as well
      if (this.index.has(docId)) {
        throw new CaseError("INTERNAL", `duplicate doc_id in case folder: ${docId}`);
      }
      this.index.set(docId, name);
    }
  }

  listIds(): string[] {
    return [...this.index.keys()].sort();
  }

  get(docId: string): LoadedText {
    if (!DOC_ID.test(docId)) throw new CaseError("INVALID_INPUT", "doc_id is not valid");
    const name = this.index.get(docId);
    const notFound = new CaseError("DOC_NOT_FOUND", `no document with doc_id ${docId}`);
    if (name === undefined) throw notFound;
    const file = path.join(this.config.root, name);
    // Re-check at read time: the file may have been replaced since the index was built.
    if (!this.isServable(file)) throw notFound;
    let bytes: Buffer;
    try {
      if (lstatSync(file).size > this.config.maxBytes) {
        throw new CaseError("FILE_TOO_LARGE", `document ${docId} exceeds the size limit`);
      }
      bytes = readFileSync(file);
    } catch (err) {
      if (err instanceof CaseError) throw err;
      throw notFound;
    }
    // ignoreBOM: keep a leading BOM like Python's utf-8 decode does (WHATWG strips it by default).
    const text = new TextDecoder("utf-8", { ignoreBOM: true }).decode(bytes);
    return { docId, text };
  }
}
