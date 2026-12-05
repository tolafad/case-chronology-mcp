"""OAuth 2.1 access-token validation for the HTTP transport (ADR-009, oauth mode).

This server is only a *resource server*: it never issues tokens or sees passwords. It checks a JWT
the identity provider issued: signature (keys from the provider's JWKS), issuer, audience, expiry
and not-before (with a little clock skew), and reads the scopes. Anything wrong returns None, and
the caller answers 401. Never logs the token or any claim except through the audit identity.

No `mcp` import: the SDK adapter lives in server.py, so this is testable on its own.
"""

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

import httpx
import jwt
from jwt import PyJWK

log = logging.getLogger(__name__)

# Asymmetric algorithms only. "none" and the HMAC family (HS*) are never accepted: with HS256 the
# public key would act as the shared secret, the classic JWT downgrade attack.
ALLOWED_ALGORITHMS = ["RS256", "RS384", "RS512", "PS256", "PS384", "PS512", "ES256", "ES384"]
CLOCK_SKEW_SECONDS = 30
JWKS_TTL_SECONDS = 300  # re-read the key set at least this often (key rotation)
JWKS_REFRESH_COOLDOWN = 30  # at most one forced refresh per window for an unknown kid
_HTTP_TIMEOUT = 5.0


@dataclass(frozen=True)
class TokenClaims:
    """The only claims we keep: who (sub), which application (client id), what (scopes), until."""

    subject: str
    client_id: str
    scopes: frozenset[str]
    expires_at: int


class JwksCache:
    """The provider's signing keys, cached, refreshed when stale or when an unknown kid appears."""

    def __init__(
        self,
        issuer: str,
        jwks_url: str | None,
        client: httpx.Client | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._issuer = issuer.rstrip("/")
        self._jwks_url = jwks_url
        # follow_redirects=False: a key endpoint that redirects elsewhere is refused, not followed.
        self._client = client or httpx.Client(timeout=_HTTP_TIMEOUT, follow_redirects=False)
        self._clock = clock
        self._keys: dict[str, PyJWK] = {}
        self._loaded_at = float("-inf")
        self._last_forced = float("-inf")
        self._lock = threading.Lock()

    def _discover(self) -> str:
        """jwks_uri from the issuer's OpenID configuration; it must live at the issuer's origin."""
        response = self._client.get(f"{self._issuer}/.well-known/openid-configuration")
        response.raise_for_status()
        uri = response.json().get("jwks_uri")
        a, b = urlparse(str(uri)), urlparse(self._issuer)
        if (a.scheme, a.netloc) != (b.scheme, b.netloc):
            raise ValueError("jwks_uri is not at the issuer's origin")
        return str(uri)

    def _load(self) -> None:
        if self._jwks_url is None:
            self._jwks_url = self._discover()
        response = self._client.get(self._jwks_url)
        response.raise_for_status()
        keys: dict[str, PyJWK] = {}
        for entry in response.json().get("keys", []):
            if entry.get("use", "sig") != "sig" or not entry.get("kid"):
                continue
            try:
                keys[entry["kid"]] = PyJWK(entry)
            except jwt.PyJWTError:
                continue  # an unsupported key type must not block the others
        self._keys = keys
        self._loaded_at = self._clock()

    def get(self, kid: str) -> PyJWK | None:
        with self._lock:
            now = self._clock()
            if now - self._loaded_at > JWKS_TTL_SECONDS:
                self._load()
            if kid not in self._keys and now - self._last_forced > JWKS_REFRESH_COOLDOWN:
                # Unknown kid: the provider may have rotated keys. Refresh, but rate-limited so a
                # stream of forged kids cannot turn this server into a request cannon.
                self._last_forced = now
                self._load()
            return self._keys.get(kid)


class OAuthValidator:
    """Validates access tokens for one issuer and one audience (this server's resource URL)."""

    def __init__(
        self,
        issuer: str,
        audience: str,
        jwks_url: str | None = None,
        client: httpx.Client | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._issuer = issuer
        self._audience = audience
        self._keys = JwksCache(issuer, jwks_url, client, clock)

    def validate(self, token: str) -> TokenClaims | None:
        """Claims of a valid token, or None. Never raises on a bad token."""
        try:
            kid = jwt.get_unverified_header(token).get("kid")
            if not isinstance(kid, str):
                return None
            key = self._keys.get(kid)
            if key is None:
                log.warning("token rejected: unknown signing key")
                return None
            claims: dict[str, Any] = jwt.decode(
                token,
                key.key,
                algorithms=ALLOWED_ALGORITHMS,
                audience=self._audience,
                issuer=self._issuer,
                leeway=CLOCK_SKEW_SECONDS,
                options={"require": ["exp", "iss", "aud", "sub"]},
            )
        except jwt.PyJWTError as exc:
            # The exception class says why (expired, bad audience...) without echoing the token.
            log.warning("token rejected: %s", type(exc).__name__)
            return None
        except (httpx.HTTPError, ValueError) as exc:
            # The provider is unreachable or its key set is unusable: fail closed.
            log.error("could not load signing keys: %s", type(exc).__name__)
            return None
        return _claims(claims)


def _claims(claims: dict[str, Any]) -> TokenClaims | None:
    subject = claims.get("sub")
    client_id = claims.get("azp") or claims.get("client_id")
    if not isinstance(subject, str) or not isinstance(client_id, str):
        return None
    raw = claims.get("scope", claims.get("scp", ""))
    scopes = raw.split() if isinstance(raw, str) else [s for s in raw if isinstance(s, str)]
    return TokenClaims(subject, client_id, frozenset(scopes), int(claims["exp"]))
