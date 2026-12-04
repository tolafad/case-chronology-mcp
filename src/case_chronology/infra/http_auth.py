"""Bearer-token check for the HTTP transport (ADR-009).

A plain ASGI middleware: ASGI is Python's servlet-filter interface, an app is just
`async def app(scope, receive, send)`, so this wraps another app the way a servlet Filter wraps a
chain. It imports neither `mcp` nor a web framework, so it lives in infra/ and is tested alone.

Only the SHA-256 of the token is configured. A request's token is hashed and compared with
hmac.compare_digest (constant time), so neither the token nor a timing difference tells an
attacker how close a guess was.
"""

import hashlib
import hmac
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
