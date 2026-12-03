"""Logging to stderr only: stdout is the MCP protocol channel."""

import logging
import sys

_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


def configure_logging(level: str) -> None:
    """Send all logs to stderr. Safe to call more than once."""
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter(_FORMAT))
    root = logging.getLogger("case_chronology")
    root.handlers[:] = [handler]  # replace, so repeated calls do not duplicate lines
    root.setLevel(level)
    root.propagate = False
