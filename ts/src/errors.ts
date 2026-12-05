/** Same codes as the Python server's CaseError; the message never contains a path. */
export type ErrorCode =
  | "DOC_NOT_FOUND"
  | "INVALID_INPUT"
  | "FILE_TOO_LARGE"
  | "INTERNAL";

export class CaseError extends Error {
  constructor(
    readonly code: ErrorCode,
    message: string,
  ) {
    super(message);
    this.name = "CaseError";
  }
}
