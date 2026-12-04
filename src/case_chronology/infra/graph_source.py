"""Read-only Microsoft Graph DocumentSource: the files directly inside one SharePoint/OneDrive
folder (ADR-010). Same port as the local store, so the domain and the tools do not change.

Security shape, mirroring the local path guard:
- Only the configured folder is listed (not recursive); every read re-fetches the item and refuses
  it unless its parent is that folder.
- The bearer token is sent to the Graph host only. Redirects are followed by hand, and the
  pre-authenticated download URL Graph redirects to never receives the token.
- Nothing about tokens, secrets or document text is logged.
"""

import logging
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Any

import httpx
from pydantic import ValidationError

from case_chronology.config import Settings
from case_chronology.domain.errors import CaseError
from case_chronology.domain.models import LoadedDocument
from case_chronology.infra.document_loader import DOC_ID, SUFFIXES, decode_document

log = logging.getLogger(__name__)

GRAPH_BASE = "https://graph.microsoft.com/v1.0"
GRAPH_SCOPE = "https://graph.microsoft.com/.default"
MAX_ATTEMPTS = 3
MAX_WAIT_SECONDS = 30.0  # a server asking for longer is treated like any other failure
_ID_RE = re.compile(r"[A-Za-z0-9!_=.-]{1,256}")

_FIELDS = "id,name,size,eTag,file,folder,parentReference,deleted"

# A token provider is any zero-argument callable returning a bearer token (Java: Supplier<String>).
TokenProvider = Callable[[], str]


def _unavailable() -> CaseError:
    return CaseError("INTERNAL", "document source unavailable")


class MsalTokenProvider:
    """Client-credentials token via msal. msal keeps the token in memory and reuses it until it
    expires, so calling this on every request is cheap."""

    def __init__(self, settings: Settings, app: Any = None) -> None:
        self._app = app if app is not None else self._build_app(settings)

    @staticmethod
    def _build_app(settings: Settings) -> Any:
        import msal  # imported here so the local-only install path never needs it

        credential: str | dict[str, str]
        if settings.graph_client_secret is not None:
            credential = settings.graph_client_secret.get_secret_value()
        else:
            if settings.graph_certificate_path is None:  # config validation prevents this
                raise CaseError("INTERNAL", "no Graph credential configured")
            try:
                pem = settings.graph_certificate_path.read_text(encoding="ascii")
            except (OSError, UnicodeDecodeError):
                # No path in the message: it can reach the client.
                raise CaseError("INTERNAL", "CASE_GRAPH_CERTIFICATE_PATH is not readable") from None
            credential = {
                "private_key": pem,
                "thumbprint": settings.graph_certificate_thumbprint or "",
            }
        return msal.ConfidentialClientApplication(
            settings.graph_client_id,
            authority=f"https://login.microsoftonline.com/{settings.graph_tenant_id}",
            client_credential=credential,
        )

    def __call__(self) -> str:
        result = self._app.acquire_token_for_client(scopes=[GRAPH_SCOPE])
        token = result.get("access_token") if isinstance(result, dict) else None
        if not isinstance(token, str) or not token:
            # The code is safe to log; error_description can carry tenant details, so it is not.
            code = result.get("error") if isinstance(result, dict) else "unknown"
            log.error("could not obtain a Graph token (%s)", code)
            raise _unavailable()
        return token


@dataclass(frozen=True)
class _Item:
    item_id: str
    name: str


class GraphDocumentSource:
    """Satisfies DocumentSource (structurally), like LocalDocumentSource."""

    def __init__(
        self,
        settings: Settings,
        token_provider: TokenProvider,
        client: httpx.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,
        base_url: str = GRAPH_BASE,
    ) -> None:
        if not (settings.graph_drive_id and settings.graph_folder_item_id):  # config checks too
            raise CaseError("INTERNAL", "Graph drive and folder are not configured")
        self._base = base_url.rstrip("/")
        self._drive = settings.graph_drive_id
        self._folder = settings.graph_folder_item_id
        self._max_bytes = settings.max_file_mb * 1024 * 1024
        self._token = token_provider
        # follow_redirects=False on purpose: see _download.
        self._client = client or httpx.Client(timeout=30.0, follow_redirects=False)
        self._sleep = sleep
        self._cache: dict[str, tuple[str, LoadedDocument]] = {}  # doc_id -> (eTag, document)
        self._index = self._build_index()

    # ------------------------------------------------------------------ HTTP plumbing

    def _wait_for(self, response: httpx.Response, attempt: int) -> float:
        header = response.headers.get("retry-after", "")
        try:
            seconds = float(header)
        except ValueError:  # absent, or an HTTP-date: fall back to a short exponential backoff
            seconds = float(2**attempt)
        return min(max(seconds, 0.0), MAX_WAIT_SECONDS)

    def _send(self, url: str, *, authorised: bool) -> httpx.Response:
        """GET with up to MAX_ATTEMPTS tries; 429/503 honour Retry-After. Other 4xx/5xx are
        returned for the caller to interpret. Any persistent failure is INTERNAL."""
        status = 0
        for attempt in range(1, MAX_ATTEMPTS + 1):
            headers = {"Authorization": f"Bearer {self._token()}"} if authorised else {}
            try:
                response = self._client.get(url, headers=headers)
            except httpx.HTTPError as exc:
                # Type only: the message can contain the URL.
                log.error("Graph request failed: %s", type(exc).__name__)
                raise _unavailable() from None
            status = response.status_code
            if status not in (429, 503):
                return response
            if attempt < MAX_ATTEMPTS:
                self._sleep(self._wait_for(response, attempt))
        log.error("Graph still unavailable after %d attempts (HTTP %s)", MAX_ATTEMPTS, status)
        raise _unavailable()

    def _graph_get(self, url: str) -> dict[str, Any]:
        if not url.startswith(self._base + "/"):  # never send the token anywhere else
            log.error("refusing a Graph URL outside %s", self._base)
            raise _unavailable()
        response = self._send(url, authorised=True)
        if response.status_code == 404:
            raise CaseError("DOC_NOT_FOUND", "no such document")
        if response.status_code != 200:
            log.error("Graph returned HTTP %s", response.status_code)
            raise _unavailable()
        try:
            body = response.json()
        except ValueError:
            log.error("Graph returned a body that is not JSON")
            raise _unavailable() from None
        if not isinstance(body, dict):
            raise _unavailable()
        return body

    # ------------------------------------------------------------------ index

    def _items_url(self, item_id: str) -> str:
        return f"{self._base}/drives/{self._drive}/items/{item_id}"

    @staticmethod
    def _accepted(entry: dict[str, Any]) -> tuple[str, str] | None:
        """(doc_id, file_type) if this entry may be served, else None. Same rules as local."""
        name = entry.get("name")
        if not isinstance(name, str) or "file" not in entry or "deleted" in entry:
            return None  # folders, packages and deleted items
        path = PurePosixPath(name)
        if name.startswith(".") or path.suffix.lower() not in SUFFIXES:
            return None
        try:
            return DOC_ID.validate_python(path.stem), SUFFIXES[path.suffix.lower()]
        except ValidationError:
            log.warning("skipping a file with an invalid doc_id stem")
            return None

    def _build_index(self) -> dict[str, _Item]:
        index: dict[str, _Item] = {}
        url: str | None = f"{self._items_url(self._folder)}/children?$select={_FIELDS}&$top=200"
        while url is not None:
            page = self._graph_get(url)
            for entry in page.get("value", []):
                accepted = self._accepted(entry)
                item_id = entry.get("id")
                parent = (entry.get("parentReference") or {}).get("id")
                if accepted is None or not isinstance(item_id, str) or parent != self._folder:
                    continue
                if not _valid_graph_id(item_id):
                    continue
                doc_id = accepted[0]
                if doc_id in index:
                    raise CaseError("INTERNAL", f"duplicate doc_id in the Graph folder: {doc_id}")
                index[doc_id] = _Item(item_id, str(entry["name"]))
            next_link = page.get("@odata.nextLink")
            url = next_link if isinstance(next_link, str) else None  # checked in _graph_get
        return index

    def list_ids(self) -> list[str]:
        return sorted(self._index)

    # ------------------------------------------------------------------ reading

    def get(self, doc_id: str) -> LoadedDocument:
        try:
            DOC_ID.validate_python(doc_id)
        except ValidationError:
            raise CaseError("INVALID_INPUT", "doc_id is not valid") from None
        item = self._index.get(doc_id)
        if item is None:
            raise CaseError("DOC_NOT_FOUND", f"no document with doc_id {doc_id}")
        not_found = CaseError("DOC_NOT_FOUND", f"no document with doc_id {doc_id}")
        # Re-fetch the metadata at read time (the Graph form of the local path re-check).
        meta = self._graph_get(f"{self._items_url(item.item_id)}?$select={_FIELDS}")
        parent = (meta.get("parentReference") or {}).get("id")
        accepted = self._accepted(meta)
        if parent != self._folder or accepted is None or accepted[0] != doc_id:
            raise not_found  # moved out of the folder, renamed, deleted or no longer a file
        size, etag = meta.get("size"), meta.get("eTag")
        if not isinstance(size, int) or not isinstance(etag, str):
            raise _unavailable()
        if size > self._max_bytes:  # before any download
            raise CaseError("FILE_TOO_LARGE", f"document {doc_id} exceeds the size limit")
        cached = self._cache.get(doc_id)
        if cached is not None and cached[0] == etag:
            return cached[1]
        data = self._download(item.item_id)
        if len(data) > self._max_bytes:  # the metadata size is not trusted either
            raise CaseError("FILE_TOO_LARGE", f"document {doc_id} exceeds the size limit")
        doc = decode_document(doc_id, accepted[1], data)
        self._cache[doc_id] = (etag, doc)  # one entry per doc: stale versions are replaced
        return doc

    def _download(self, item_id: str) -> bytes:
        url = f"{self._items_url(item_id)}/content"
        response = self._send(url, authorised=True)
        if response.status_code in (301, 302, 303, 307, 308):
            location = response.headers.get("location", "")
            if not location.startswith("https://"):
                raise _unavailable()
            # Graph hands back a short-lived pre-authenticated URL on another host: no token there.
            response = self._send(location, authorised=False)
        if response.status_code == 404:
            raise CaseError("DOC_NOT_FOUND", "no such document")
        if response.status_code != 200:
            log.error("Graph download returned HTTP %s", response.status_code)
            raise _unavailable()
        return response.content


def _valid_graph_id(value: str) -> bool:
    """Item ids go into URLs; accept only the characters Graph ids contain."""
    return _ID_RE.fullmatch(value) is not None
