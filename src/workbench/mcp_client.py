"""One MCP client session to the case-chronology server over stdio, as Claude Desktop does it."""

import asyncio
import json
import os
import re
import sys
from contextlib import AsyncExitStack
from datetime import timedelta
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.types import CallToolResult, TextContent

from workbench.config import WorkbenchSettings

CALL_TIMEOUT_SECONDS = 30.0
# Matching settings the server child also gets when set, so results agree with other set-ups. The
# SDK passes the child only a small safe list of variables plus these: nothing else is inherited.
_PASS_THROUGH = ("CASE_DATE_ORDER", "CASE_MATCH_WINDOW_DAYS", "CASE_NAME_MATCH_THRESHOLD")
_PREFIX = re.compile(r"^Error executing tool \w+: ")
_CODE = re.compile(r"^([A-Z_]+): ")


class ToolError(Exception):
    """The tool ran and said no. `code` is the server's CaseError code, if it sent one."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message
        match = _CODE.match(message)
        self.code = match.group(1) if match else None


class SessionUnavailableError(Exception):
    """No usable MCP session: not started, process gone, or the call timed out."""


def server_parameters(settings: WorkbenchSettings) -> StdioServerParameters:
    env = {"CASE_ROOT": str(settings.root), "CASE_AUDIT_LOG": str(settings.audit_log)}
    env |= {name: os.environ[name] for name in _PASS_THROUGH if name in os.environ}
    # sys.executable: the same interpreter (and installed packages) as this process.
    return StdioServerParameters(
        command=sys.executable, args=["-m", "case_chronology.server"], env=env
    )


def parse_result(result: CallToolResult) -> dict[str, Any]:
    """The tool's JSON object, from structuredContent or else from the text content."""
    text = "".join(c.text for c in result.content if isinstance(c, TextContent))
    if result.isError:
        raise ToolError(_PREFIX.sub("", text))
    if result.structuredContent is not None:
        return result.structuredContent
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        raise ToolError("the tool returned no JSON") from None
    if not isinstance(parsed, dict):
        raise ToolError("the tool returned no JSON object")
    return parsed


class ChronologyClient:
    def __init__(self, timeout: float = CALL_TIMEOUT_SECONDS) -> None:
        self._timeout = timeout
        self._session: ClientSession | None = None
        # AsyncExitStack: like try-with-resources for resources opened here and closed later.
        self._stack = AsyncExitStack()
        # One session, so requests take turns (an async `synchronized`).
        self._lock = asyncio.Lock()

    async def start(self, params: StdioServerParameters) -> None:
        """Must be awaited from the same task that later calls close() (an anyio rule)."""
        read, write = await self._stack.enter_async_context(stdio_client(params))
        session = await self._stack.enter_async_context(ClientSession(read, write))
        async with asyncio.timeout(self._timeout):
            await session.initialize()
        self._session = session

    async def close(self) -> None:
        self._session = None
        await self._stack.aclose()

    async def list_tools(self) -> list[str]:
        async with self._lock:
            session = self._require_session()
            try:
                async with asyncio.timeout(self._timeout):
                    listed = await session.list_tools()
            except Exception as exc:  # any transport or protocol failure
                raise SessionUnavailableError(type(exc).__name__) from None
        return [tool.name for tool in listed.tools]

    async def call(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        async with self._lock:
            session = self._require_session()
            try:
                result = await session.call_tool(
                    tool, arguments, read_timeout_seconds=timedelta(seconds=self._timeout)
                )
            except Exception as exc:  # closed pipe, timeout, protocol error
                raise SessionUnavailableError(type(exc).__name__) from None
        return parse_result(result)

    def _require_session(self) -> ClientSession:
        if self._session is None:
            raise SessionUnavailableError("not started")
        return self._session
