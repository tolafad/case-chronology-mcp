"""Shared fixtures: the real sample case, loaded once per test session."""

from pathlib import Path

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
