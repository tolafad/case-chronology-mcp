"""Turn the bytes of a .txt/.md/.pdf into a LoadedDocument. Shared by every DocumentSource, so a
file parses the same way whether it came from a folder or from Microsoft Graph."""

import io
import logging

from pydantic import TypeAdapter
from pypdf import PdfReader

from case_chronology.domain.errors import CaseError
from case_chronology.domain.models import DocId, LoadedDocument

log = logging.getLogger(__name__)

# suffix -> file_type. A dict used as a lookup table (Java: an EnumMap / static Map.of).
SUFFIXES = {".txt": "txt", ".md": "md", ".pdf": "pdf"}
DOC_ID = TypeAdapter(DocId)


def decode_document(doc_id: str, file_type: str, data: bytes) -> LoadedDocument:
    """Parse `data`. Parser failures become INTERNAL; the detail goes to stderr only."""
    try:
        if file_type == "pdf":
            pages = [(p.extract_text() or "") for p in PdfReader(io.BytesIO(data)).pages]
        else:
            raw = data.decode("utf-8", errors="replace")
            pages = [raw.replace("\r\n", "\n").replace("\r", "\n")]
    except Exception as exc:  # pypdf raises many types
        log.error("could not read %s: %s", doc_id, exc)
        raise CaseError("INTERNAL", "could not read document") from exc
    return LoadedDocument.model_validate(
        {"doc_id": doc_id, "file_type": file_type, "pages": pages, "size_bytes": len(data)}
    )
