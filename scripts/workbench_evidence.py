"""Regenerate evidence/ticket-17-health.txt and ticket-17-chronology.txt.

Runs the workbench in-process (its real MCP server child, against sample_case/) and writes UTF-8
itself, so no shell redirect can re-encode the output. The chronology carries its build time.
"""

import json
import os
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

from workbench.app import app

ROOT = Path(__file__).resolve().parent.parent


def render(method: str, path: str, status: int, body: object) -> str:
    return f"{method} {path}\nHTTP {status}\n{json.dumps(body, indent=2, ensure_ascii=False)}\n"


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["CASE_ROOT"] = str(ROOT / "sample_case")
        os.environ["CASE_AUDIT_LOG"] = str(Path(tmp) / "audit.jsonl")
        with TestClient(app, base_url="http://127.0.0.1") as client:
            for method, path, name in (
                ("GET", "/health", "health"),
                ("POST", "/chronology", "chronology"),
            ):
                response = client.request(method, path)
                response.raise_for_status()
                text = render(method, path, response.status_code, response.json())
                target = ROOT / "evidence" / f"ticket-17-{name}.txt"
                target.write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
