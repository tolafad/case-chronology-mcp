"""Ports: what the domain needs from the outside world, without saying how it is provided."""

from typing import Protocol

from case_chronology.domain.models import LoadedDocument


class DocumentSource(Protocol):
    """Anything that can list and load case documents (local folder now, Graph later).

    typing.Protocol is *structural*: a class satisfies it just by having these methods, with no
    `implements` clause. mypy checks the match statically.
    """

    def list_ids(self) -> list[str]:
        """All doc_ids, sorted."""
        ...

    def get(self, doc_id: str) -> LoadedDocument:
        """Load one document or raise CaseError (INVALID_INPUT / DOC_NOT_FOUND / ...)."""
        ...
