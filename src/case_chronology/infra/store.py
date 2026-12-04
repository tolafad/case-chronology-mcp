"""Local-folder DocumentSource with a startup index and a path guard."""

import logging
from pathlib import Path

from pydantic import ValidationError

from case_chronology.config import Settings
from case_chronology.domain.errors import CaseError
from case_chronology.domain.models import LoadedDocument
from case_chronology.infra.document_loader import DOC_ID, SUFFIXES, decode_document

log = logging.getLogger(__name__)


class LocalDocumentSource:
    """Satisfies DocumentSource (structurally; no `implements` needed)."""

    def __init__(self, settings: Settings) -> None:
        self._root = settings.root.resolve()
        self._max_bytes = settings.max_file_mb * 1024 * 1024
        self._cache: dict[tuple[str, int], LoadedDocument] = {}
        self._index = self._build_index()

    def _inside_root(self, path: Path) -> bool:
        return path.resolve().is_relative_to(self._root)

    def _build_index(self) -> dict[str, Path]:
        index: dict[str, Path] = {}
        for path in sorted(self._root.iterdir()):  # top level only: not recursive
            if (
                path.name.startswith(".")
                or path.suffix.lower() not in SUFFIXES
                or path.is_symlink()
                or not path.is_file()
                or not self._inside_root(path)
            ):
                continue
            try:
                doc_id = DOC_ID.validate_python(path.stem)
            except ValidationError:
                log.warning("skipping file with invalid doc_id stem: %s", path.name)
                continue
            if doc_id in index:
                raise CaseError("INTERNAL", f"duplicate doc_id in case folder: {doc_id}")
            index[doc_id] = path
        return index

    def list_ids(self) -> list[str]:
        return sorted(self._index)

    def get(self, doc_id: str) -> LoadedDocument:
        try:
            DOC_ID.validate_python(doc_id)
        except ValidationError:
            raise CaseError("INVALID_INPUT", "doc_id is not valid") from None
        path = self._index.get(doc_id)
        if path is None:
            raise CaseError("DOC_NOT_FOUND", f"no document with doc_id {doc_id}")
        # Re-check at read time: the file may have changed since the index was built.
        try:
            if path.is_symlink() or not path.is_file() or not self._inside_root(path):
                raise CaseError("DOC_NOT_FOUND", f"no document with doc_id {doc_id}")
            stat = path.stat()
        except OSError:
            raise CaseError("DOC_NOT_FOUND", f"no document with doc_id {doc_id}") from None
        if stat.st_size > self._max_bytes:
            raise CaseError("FILE_TOO_LARGE", f"document {doc_id} exceeds the size limit")
        key = (doc_id, stat.st_mtime_ns)
        if (cached := self._cache.get(key)) is not None:
            return cached
        doc = self._load(doc_id, path)
        # Drop stale versions of this doc so the cache cannot grow without bound.
        self._cache = {k: v for k, v in self._cache.items() if k[0] != doc_id}
        self._cache[key] = doc
        return doc

    def _load(self, doc_id: str, path: Path) -> LoadedDocument:
        try:
            data = path.read_bytes()
        except FileNotFoundError:
            raise CaseError("DOC_NOT_FOUND", f"no document with doc_id {doc_id}") from None
        except OSError as exc:
            log.error("could not read %s: %s", doc_id, exc)
            raise CaseError("INTERNAL", "could not read document") from exc
        return decode_document(doc_id, SUFFIXES[path.suffix.lower()], data)
