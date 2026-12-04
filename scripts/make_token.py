"""Print a new random bearer token and the SHA-256 the server needs (ADR-009).

Run: uv run python scripts/make_token.py
Give the TOKEN to the client (once, over a safe channel) and put only the HASH in the server's
settings as CASE_AUTH_TOKEN_SHA256. The server never stores or logs the token. Run it again to
rotate: the old token stops working when the old hash is replaced.
"""

import secrets
import sys

from case_chronology.infra.http_auth import token_hash


def main() -> int:
    token = secrets.token_urlsafe(32)  # 256 bits from the operating system's random source
    sys.stdout.write(f"TOKEN={token}\nCASE_AUTH_TOKEN_SHA256={token_hash(token)}\n")
    sys.stderr.write("Keep the token secret. Only the hash goes in the server's settings.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
