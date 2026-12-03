"""Errors that are safe to show to the MCP client."""

from typing import Literal

ErrorCode = Literal[
    "DOC_NOT_FOUND", "INVALID_INPUT", "WRITE_DISABLED", "FILE_TOO_LARGE", "INTERNAL"
]


class CaseError(Exception):
    """Error with a stable code and a message that never contains paths or document text."""

    def __init__(self, code: ErrorCode, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code: ErrorCode = code
        self.message = message
