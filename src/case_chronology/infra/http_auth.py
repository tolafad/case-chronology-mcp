"""Bearer-token check for the HTTP transport (ADR-009).

A plain ASGI middleware: ASGI is Python's servlet-filter interface, an app is just
`async def app(scope, receive, send)`, so this wraps another app the way a servlet Filter wraps a
chain. It imports neither `mcp` nor a web framework, so it lives in infra/ and is tested alone.

Only the SHA-256 of the token is configured. A request's token is hashed and compared with
hmac.compare_digest (constant time), so neither the token nor a timing difference tells an
attacker how close a guess was.
"""

import asyncio
import hashlib
import hmac
import json
import logging
from collections.abc import Awaitable, Callable, MutableMapping
from typing import Any

log = logging.getLogger(__name__)

Scope = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[MutableMapping[str, Any]]]
Send = Callable[[MutableMapping[str, Any]], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]

_UNAUTHORIZED_BODY = b'{"error":"unauthorized"}'  # same for every failure: no hint about why


def token_hash(token: str) -> str:
    """Hex SHA-256 of a token (what CASE_AUTH_TOKEN_SHA256 holds)."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def client_label(expected_sha256: str) -> str:
    """The audit `client` value: a short, non-reversible handle for the configured token."""
    return f"bearer:{expected_sha256[:8]}"


def _bearer_token(scope: Scope) -> str | None:
    """Return the token from `Authorization: Bearer <token>`, or None if absent or malformed."""
    headers: list[tuple[bytes, bytes]] = scope.get("headers", [])
    for name, value in headers:
        if name.lower() == b"authorization":
            scheme, _, token = value.decode("latin-1").partition(" ")
            token = token.strip()
            return token if scheme.lower() == "bearer" and token else None
    return None


class BearerAuthMiddleware:
    """Reject every HTTP request that does not carry the configured bearer token."""

    def __init__(self, app: ASGIApp, expected_sha256: str) -> None:
        self._app = app
        self._expected = expected_sha256.lower().encode("ascii")

    def accepts(self, token: str | None) -> bool:
        if token is None:
            return False
        try:
            candidate = token_hash(token).encode("ascii")
        except UnicodeEncodeError:  # a lone surrogate cannot be hashed: it is just wrong
            return False
        return hmac.compare_digest(candidate, self._expected)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan":  # start-up and shutdown of the wrapped app
            await self._app(scope, receive, send)
            return
        if scope["type"] != "http":  # nothing else is served: refuse rather than skip the check
            await _refuse_websocket(scope, receive, send)
            return
        if not self.accepts(_bearer_token(scope)):
            log.warning("rejected an HTTP request without a valid bearer token")  # never the token
            await _unauthorized(send)
            return
        await self._app(scope, receive, send)


async def _unauthorized(send: Send) -> None:
    await send(
        {
            "type": "http.response.start",
            "status": 401,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(_UNAUTHORIZED_BODY)).encode("ascii")),
                (b"www-authenticate", b"Bearer"),
            ],
        }
    )
    await send({"type": "http.response.body", "body": _UNAUTHORIZED_BODY})


async def _refuse_websocket(scope: Scope, receive: Receive, send: Send) -> None:
    if scope["type"] == "websocket":
        await receive()  # consume the connect message, then close with policy violation
        await send({"type": "websocket.close", "code": 1008})


# --------------------------------------------------------------------------- oauth mode (ADR-009)

MAX_PEEK_BYTES = 1024 * 1024  # a JSON-RPC request larger than this is refused, never buffered


async def _json_response(
    send: Send, status: int, body: Any, headers: list[tuple[bytes, bytes]]
) -> None:
    payload = json.dumps(body, separators=(",", ":")).encode("utf-8")
    await send(
        {
            "type": "http.response.start",
            "status": status,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(payload)).encode("ascii")),
                *headers,
            ],
        }
    )
    await send({"type": "http.response.body", "body": payload})


def _called_tools(raw: bytes) -> set[str]:
    """Names of the tools a JSON-RPC body asks to call (a single message or a batch)."""
    try:
        data = json.loads(raw)
    except ValueError:
        return set()  # not JSON: the inner app answers with its own 400
    messages = data if isinstance(data, list) else [data]
    names: set[str] = set()
    for message in messages:
        if isinstance(message, dict) and message.get("method") == "tools/call":
            params = message.get("params")
            name = params.get("name") if isinstance(params, dict) else None
            if isinstance(name, str):
                names.add(name)
    return names


class OAuthScopeGuard:
    """Two jobs the SDK's endpoint-wide scope check cannot do (ADR-009):

    1. Serve the protected-resource metadata (RFC 9728) listing *every* scope, without a token.
    2. Per-tool scopes: a valid token without the scope a tool needs gets 403 insufficient_scope.

    It only decides about tokens it can fully validate. A missing or bad token passes through
    untouched, so the SDK's own middleware stays the single source of the 401 and its
    `resource_metadata` header. (Validation runs twice for tool calls; the key set is cached.)
    """

    def __init__(
        self,
        app: ASGIApp,
        validate: Callable[[str], Any],
        tool_scopes: dict[str, str],
        metadata: dict[str, Any],
        metadata_paths: tuple[str, ...],
        resource_metadata_url: str,
        mcp_path: str = "/mcp",
    ) -> None:
        self._app = app
        self._validate = validate  # token -> object with .scopes, or None (blocking: run in thread)
        self._tool_scopes = tool_scopes
        self._metadata = metadata
        self._metadata_paths = metadata_paths
        self._resource_metadata_url = resource_metadata_url
        self._mcp_path = mcp_path

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        method, path = scope.get("method", ""), scope.get("path", "")
        if method == "GET" and path in self._metadata_paths:
            await _json_response(send, 200, self._metadata, [(b"cache-control", b"max-age=300")])
            return
        token = _bearer_token(scope)
        if method != "POST" or path != self._mcp_path or token is None:
            await self._app(scope, receive, send)
            return
        claims = await asyncio.to_thread(self._validate, token)
        if claims is None:  # invalid token: the SDK layer answers 401
            await self._app(scope, receive, send)
            return
        body = bytearray()
        while True:
            message = await receive()
            if message["type"] != "http.request":  # the client went away
                return
            body += message.get("body", b"")
            if len(body) > MAX_PEEK_BYTES:
                await _json_response(send, 413, {"error": "request_too_large"}, [])
                return
            if not message.get("more_body", False):
                break
        for tool in _called_tools(bytes(body)):
            needed = self._tool_scopes.get(tool)
            if needed is not None and needed not in claims.scopes:
                header = (
                    f'Bearer error="insufficient_scope", scope="{needed}", '
                    f'resource_metadata="{self._resource_metadata_url}"'
                )
                await _json_response(
                    send,
                    403,
                    {
                        "error": "insufficient_scope",
                        "error_description": f"Required scope: {needed}",
                    },
                    [(b"www-authenticate", header.encode("ascii"))],
                )
                return
        replayed = False

        async def replay() -> MutableMapping[str, Any]:
            nonlocal replayed
            if not replayed:  # hand the buffered body to the inner app exactly once
                replayed = True
                return {"type": "http.request", "body": bytes(body), "more_body": False}
            return await receive()

        await self._app(scope, replay, send)
