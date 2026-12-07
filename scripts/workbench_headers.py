"""Regenerate evidence/ticket-18-headers.txt: the response headers of `HEAD /` (what curl -I shows).

In-process, so no server has to be running; headers that change on every run are left out.
"""

from pathlib import Path

from fastapi.testclient import TestClient

from workbench.app import app

ROOT = Path(__file__).resolve().parent.parent
_VOLATILE = {"date", "etag", "last-modified"}


def main() -> None:
    response = TestClient(app, base_url="http://127.0.0.1").head("/")
    response.raise_for_status()
    lines = ["HEAD /", f"HTTP {response.status_code}"]
    lines += [f"{k}: {v}" for k, v in response.headers.items() if k not in _VOLATILE]
    target = ROOT / "evidence" / "ticket-18-headers.txt"
    target.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
