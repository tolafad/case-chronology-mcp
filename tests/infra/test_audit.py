import asyncio
import json
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest

from case_chronology.domain.errors import CaseError
from case_chronology.infra.audit import AuditLog, audited, sanitise_args

FIXED = datetime(2024, 5, 1, 12, 0, tzinfo=UTC)


def _lines(path: Path) -> list[dict[str, object]]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]


def test_sync_call_records_all_fields(tmp_path: Path) -> None:
    log_path = tmp_path / "logs" / "audit.jsonl"  # parent folder is created
    log = AuditLog(log_path, clock=lambda: FIXED)

    @audited("list_documents", log)
    def tool(doc_type: str | None = None) -> list[str]:
        return ["a", "b"]

    assert tool(doc_type="email") == ["a", "b"]
    (rec,) = _lines(log_path)
    assert set(rec) == {
        "ts", "tool", "client", "args", "outcome", "duration_ms", "result_count", "error_code"
    }  # fmt: skip
    assert rec["ts"] == "2024-05-01T12:00:00+00:00"
    assert rec["tool"] == "list_documents"
    assert rec["args"] == {"doc_type": "email"}
    assert rec["outcome"] == "ok"
    assert rec["result_count"] == 2
    assert rec["error_code"] is None
    assert isinstance(rec["duration_ms"], int)


def test_async_call_recorded(tmp_path: Path) -> None:
    log_path = tmp_path / "a.jsonl"
    log = AuditLog(log_path)

    @audited("search_documents", log)
    async def tool(query: str) -> dict[str, list[int]]:
        return {"results": [1, 2, 3]}

    assert asyncio.run(tool("kestrel")) == {"results": [1, 2, 3]}
    (rec,) = _lines(log_path)
    assert rec["result_count"] == 3
    assert rec["args"] == {"query": "kestrel"}
    assert tool.__name__ == "tool"  # functools.wraps keeps the signature identity


def test_error_path_records_code_and_reraises(tmp_path: Path) -> None:
    log_path = tmp_path / "a.jsonl"
    log = AuditLog(log_path)

    @audited("read_document", log)
    def boom(doc_id: str) -> None:
        raise CaseError("DOC_NOT_FOUND", "nope")

    @audited("read_document", log)
    def crash() -> None:
        raise ValueError("secret detail")

    with pytest.raises(CaseError):
        boom("x")
    with pytest.raises(ValueError, match="secret detail"):
        crash()
    first, second = _lines(log_path)
    assert (first["outcome"], first["error_code"], first["result_count"]) == (
        "error",
        "DOC_NOT_FOUND",
        None,
    )
    assert second["error_code"] == "INTERNAL"
    assert "secret detail" not in log_path.read_text(encoding="utf-8")


def test_long_query_truncated_and_odd_types_dropped() -> None:
    args = sanitise_args(
        {
            "q": "x" * 150,
            "n": 3,
            "flag": True,
            "none": None,
            "ids": ["a", "b"],
            "obj": object(),
            "mixed": ["a", 1],
            "f": 1.5,
        }  # fmt: skip
    )
    assert args["q"] == "x" * 100 + "…[truncated]"
    assert args["n"] == 3 and args["flag"] is True and args["none"] is None
    assert args["ids"] == ["a", "b"]
    assert set(args) == {"q", "n", "flag", "none", "ids"}


def test_return_value_never_logged(tmp_path: Path) -> None:
    log_path = tmp_path / "a.jsonl"
    log = AuditLog(log_path)

    @audited("read_document", log)
    def tool() -> dict[str, str]:
        return {"text": "TOP-SECRET-QUOTE"}

    tool()
    assert "TOP-SECRET-QUOTE" not in log_path.read_text(encoding="utf-8")


def test_fail_closed_when_log_unwritable(tmp_path: Path) -> None:
    log = AuditLog(tmp_path)  # a directory cannot be opened for append

    called: list[int] = []

    @audited("t", log)
    def tool() -> str:
        called.append(1)
        return "data"

    with pytest.raises(CaseError) as exc:
        tool()
    assert (exc.value.code, exc.value.message) == ("INTERNAL", "audit log unavailable")
    assert str(tmp_path) not in exc.value.message


def test_timestamp_is_utc_even_for_aware_non_utc_clock(tmp_path: Path) -> None:
    log_path = tmp_path / "a.jsonl"
    plus2 = timezone(timedelta(hours=2))
    log = AuditLog(log_path, clock=lambda: datetime(2024, 5, 1, 14, 0, tzinfo=plus2))
    log.write({"ts": log.now_iso()})
    assert _lines(log_path)[0]["ts"] == "2024-05-01T12:00:00+00:00"


def test_lines_are_appended(tmp_path: Path) -> None:
    log_path = tmp_path / "a.jsonl"
    log = AuditLog(log_path)

    @audited("t", log)
    def tool() -> list[int]:
        return []

    tool()
    tool()
    assert len(_lines(log_path)) == 2
