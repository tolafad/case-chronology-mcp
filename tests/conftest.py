"""Shared fixtures: the real sample case, loaded once per test session."""

from pathlib import Path
from typing import Any

import pytest

from case_chronology.config import Settings
from case_chronology.domain.models import Cast, LoadedDocument
from case_chronology.infra.cast_loader import load_cast
from case_chronology.infra.store import LocalDocumentSource

CASE = Path(__file__).resolve().parent.parent / "sample_case"


@pytest.fixture(scope="session")
def sample_docs() -> list[LoadedDocument]:
    source = LocalDocumentSource(Settings(root=CASE))  # type: ignore[call-arg]
    return [source.get(i) for i in source.list_ids()]


@pytest.fixture(scope="session")
def sample_cast() -> Cast:
    return load_cast(CASE)


@pytest.fixture
def no_real_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fail any connection to a non-loopback address. Loopback stays open because asyncio on
    Windows builds its event loop from a loopback socket pair; real Graph hosts never are."""
    import socket

    real_connect = socket.socket.connect

    def guarded(self: socket.socket, address: Any) -> None:
        host = address[0] if isinstance(address, tuple) else address
        if host not in ("127.0.0.1", "::1", "localhost"):
            raise AssertionError(f"a real network connection was attempted: {host}")
        real_connect(self, address)

    monkeypatch.setattr(socket.socket, "connect", guarded)
