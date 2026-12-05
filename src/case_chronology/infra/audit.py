"""Append-only JSON-lines audit log and the @audited decorator.

Never logs document text, snippets, quotes or return values: only argument names and short
scalar values, plus counts and outcome.
"""

import functools
import inspect
import json
import logging
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from case_chronology.domain.errors import CaseError

log = logging.getLogger(__name__)
_MAX_STR = 100
_COUNT_KEYS = ("documents", "results", "events", "entries")


def utc_now() -> datetime:
    return datetime.now(UTC)


class AuditLog:
    """Thread-safe appender. Fails closed: a write error raises CaseError INTERNAL."""

    def __init__(
        self,
        path: Path,
        clock: Callable[[], datetime] = utc_now,
        client: str = "stdio",
        identity: Callable[[], tuple[str, str] | None] | None = None,
    ) -> None:
        self._path = path
        self._clock = clock
        # Who is calling: "stdio" or "bearer:<first 8 chars of the token hash>" (never the token).
        self.client = client
        # Per-call caller (oauth mode): returns ("oauth:<sub>", client_id) or None. Asked at write
        # time, inside the tool call, because one server process serves many callers.
        self._identity = identity
        self._lock = threading.Lock()

    def caller(self) -> tuple[str, str] | None:
        return self._identity() if self._identity is not None else None

    def now_iso(self) -> str:
        return self._clock().astimezone(UTC).isoformat()

    def write(self, record: dict[str, Any]) -> None:
        line = json.dumps(record, ensure_ascii=False, separators=(",", ":"))
        try:
            with self._lock:
                self._path.parent.mkdir(parents=True, exist_ok=True)
                with self._path.open("a", encoding="utf-8") as fh:
                    fh.write(line + "\n")
                    fh.flush()
        except OSError as exc:
            log.error("audit write failed: %s", exc)  # path/details to stderr only
            raise CaseError("INTERNAL", "audit log unavailable") from exc


def _clean_value(value: Any) -> Any:
    if isinstance(value, str):
        return value if len(value) <= _MAX_STR else value[:_MAX_STR] + "…[truncated]"
    return value


def sanitise_args(args: dict[str, Any]) -> dict[str, Any]:
    """Keep str/int/bool/None/list[str] values only; truncate long strings."""
    out: dict[str, Any] = {}
    for name, value in args.items():
        if isinstance(value, str | int | bool) or value is None:  # bool is an int subclass
            out[name] = _clean_value(value)
        elif isinstance(value, list) and all(isinstance(v, str) for v in value):
            out[name] = [_clean_value(v) for v in value]
    return out


def _result_count(result: Any) -> int | None:
    if isinstance(result, list):
        return len(result)
    if isinstance(result, dict):
        for key in _COUNT_KEYS:
            if key in result:
                value = result[key]
                return len(value) if hasattr(value, "__len__") else None
    return None


def audited(tool_name: str, audit_log: AuditLog) -> Callable[[Callable[..., Any]], Any]:
    """Decorator factory (like a Spring @Aspect around-advice, but a plain higher-order function).

    `audited("x", log)` returns a decorator; applying it returns a wrapper that records one line
    per call. functools.wraps keeps the original name/signature, which FastMCP reads to build the
    tool schema. Sync and async functions each get a wrapper of the right kind.
    """

    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        sig = inspect.signature(func)

        def record(
            bound_args: dict[str, Any], start: float, result: Any, exc: BaseException | None
        ) -> None:
            code: str | None = None
            if exc is not None:
                code = exc.code if isinstance(exc, CaseError) else "INTERNAL"
            who = audit_log.caller()
            audit_log.write(
                {
                    "ts": audit_log.now_iso(),
                    "tool": tool_name,
                    "client": who[0] if who else audit_log.client,
                    "args": sanitise_args(bound_args),
                    "outcome": "error" if exc is not None else "ok",
                    "duration_ms": round((time.perf_counter() - start) * 1000),
                    "result_count": None if exc is not None else _result_count(result),
                    "error_code": code,
                    **({"client_id": who[1]} if who else {}),  # only in oauth mode
                }
            )

        def bind(args: tuple[Any, ...], kwargs: dict[str, Any]) -> dict[str, Any]:
            try:
                return dict(sig.bind(*args, **kwargs).arguments)
            except TypeError:
                return dict(kwargs)

        if inspect.iscoroutinefunction(func):

            @functools.wraps(func)
            async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                start, bound = time.perf_counter(), bind(args, kwargs)
                try:
                    result = await func(*args, **kwargs)
                except BaseException as exc:
                    record(bound, start, None, exc)  # may raise "audit log unavailable"
                    raise
                record(bound, start, result, None)  # fail closed: no audit line, no data
                return result

            return async_wrapper

        @functools.wraps(func)
        def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
            start, bound = time.perf_counter(), bind(args, kwargs)
            try:
                result = func(*args, **kwargs)
            except BaseException as exc:
                record(bound, start, None, exc)
                raise
            record(bound, start, result, None)
            return result

        return sync_wrapper

    return decorator
