"""Manual check for the server's OAuth mode (Ticket 16) against the local Keycloak.

Prints one request and its answer in a form that is safe to save under evidence/: the access token
and the client secret are replaced by <redacted> before anything is printed.

  python scripts/oauth_smoke.py no-token                  # expect 401 + WWW-Authenticate
  python scripts/oauth_smoke.py read                      # token with case.read: list_documents
  python scripts/oauth_smoke.py export-denied             # token with case.read only: export -> 403

Needs the server running in oauth mode and CASE_KEYCLOAK_CLIENT_SECRET in the shell (RUNBOOK 6b).
Other settings default to the values in docker-compose.yml and the RUNBOOK.
"""

import os
import sys

import httpx

SERVER = os.environ.get("SMOKE_SERVER_URL", "http://127.0.0.1:8765/mcp")
TOKEN_URL = os.environ.get(
    "SMOKE_TOKEN_URL",
    "http://127.0.0.1:8080/realms/case-chronology/protocol/openid-connect/token",
)
CLIENT_ID = os.environ.get("SMOKE_CLIENT_ID", "case-chronology-test-client")
HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
INIT = {
    "jsonrpc": "2.0", "id": 1, "method": "initialize",
    "params": {"protocolVersion": "2025-03-26", "capabilities": {},
               "clientInfo": {"name": "oauth-smoke", "version": "0"}},
}  # fmt: skip


def redact(text: str, secrets: list[str]) -> str:
    """Replace every secret (token, client secret) in `text`; empty strings are ignored."""
    for secret in secrets:
        if secret:
            text = text.replace(secret, "<redacted>")
    return text


def get_token(client: httpx.Client, scope: str, secret: str) -> str:
    response = client.post(
        TOKEN_URL,
        data={"grant_type": "client_credentials", "client_id": CLIENT_ID,
              "client_secret": secret, "scope": scope},
    )  # fmt: skip
    response.raise_for_status()
    return str(response.json()["access_token"])


def show(label: str, response: httpx.Response, secrets: list[str]) -> None:
    print(f"## {label}")
    print(f"HTTP {response.status_code}")
    for name in ("www-authenticate", "content-type"):
        if name in response.headers:
            print(f"{name}: {redact(response.headers[name], secrets)}")
    print(redact(response.text[:1500], secrets))
    print()


def main(argv: list[str]) -> int:
    case = argv[0] if argv else ""
    if case not in {"no-token", "read", "export-denied"}:
        print(__doc__)
        return 2
    secret = os.environ.get("CASE_KEYCLOAK_CLIENT_SECRET", "")
    if case != "no-token" and not secret:
        print("set CASE_KEYCLOAK_CLIENT_SECRET in your shell first (RUNBOOK 6b)")
        return 2
    with httpx.Client(timeout=15.0) as client:
        if case == "no-token":
            show("initialize without a token", client.post(SERVER, json=INIT, headers=HEADERS), [])
            return 0
        token = get_token(client, "case.read", secret)
        secrets = [token, secret]
        headers = {**HEADERS, "Authorization": f"Bearer {token}"}
        first = client.post(SERVER, json=INIT, headers=headers)
        show("initialize with a case.read token", first, secrets)
        headers["mcp-session-id"] = first.headers.get("mcp-session-id", "")
        note = {"jsonrpc": "2.0", "method": "notifications/initialized"}
        client.post(SERVER, json=note, headers=headers)
        if case == "read":
            call = {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                    "params": {"name": "list_documents", "arguments": {}}}  # fmt: skip
            show(
                "list_documents with a case.read token",
                client.post(SERVER, json=call, headers=headers),
                secrets,
            )
        else:
            call = {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                    "params": {"name": "export_chronology_docx",
                               "arguments": {"matter_name": "Smoke test"}}}  # fmt: skip
            show(
                "export_chronology_docx with a case.read-only token",
                client.post(SERVER, json=call, headers=headers),
                secrets,
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
