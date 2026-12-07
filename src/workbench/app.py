"""FastAPI app: REST endpoints over the MCP tools. No business logic here.

Search terms and person names travel in POST bodies, never in URLs, and the request log holds the
route template, not the path (ADR-012).
"""

import logging
import mimetypes
import sys
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path as FilePath
from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException, Path, Query, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from workbench import models
from workbench.config import LOOPBACK_HOSTS, WorkbenchSettings
from workbench.mcp_client import (
    ChronologyClient,
    SessionUnavailableError,
    ToolError,
    server_parameters,
)
from workbench.rows import OutputFormatError, build_rows

request_log = logging.getLogger("workbench.requests")
_STATUS_BY_CODE = {"DOC_NOT_FOUND": 404, "INVALID_INPUT": 400, "FILE_TOO_LARGE": 400}

STATIC_DIR = FilePath(__file__).parent / "static"
# Same-origin only, no inline script or style (ADR-013).
SECURITY_HEADERS = {
    "Cache-Control": "no-store",
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
        "img-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}

# Windows takes these from the registry, which can be wrong; with nosniff the browser would then
# refuse to run the script.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")

DocIdPath = Annotated[str, Path(pattern=r"^[A-Za-z0-9_-]{1,64}$")]


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Startup before `yield`, shutdown after it (like @PostConstruct and @PreDestroy)."""
    client = ChronologyClient()
    try:
        await client.start(server_parameters(WorkbenchSettings()))
        app.state.client = client
        yield
    finally:
        app.state.client = None
        await client.close()


def get_client(request: Request) -> ChronologyClient:
    """Injected with Depends (like @Autowired); tests override it with a fake."""
    client: ChronologyClient | None = getattr(request.app.state, "client", None)
    if client is None:
        raise SessionUnavailableError("not started")
    return client


Client = Annotated[ChronologyClient, Depends(get_client)]


def require_json(request: Request) -> None:
    """A cross-site page cannot send application/json without a CORS preflight, which fails here."""
    media_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if media_type != "application/json":
        raise HTTPException(415, "Content-Type must be application/json")


def _configure_logging() -> None:
    # uvicorn's own access log prints full URLs, including ids that name people.
    logging.getLogger("uvicorn.access").disabled = True
    if not request_log.handlers:
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(logging.Formatter("%(asctime)s %(name)s %(message)s"))
        request_log.addHandler(handler)
        request_log.setLevel(logging.INFO)


def create_app() -> FastAPI:
    _configure_logging()
    # The interactive docs pages load scripts from a public CDN, so they are off.
    app = FastAPI(title="Chronology Workbench", lifespan=lifespan, docs_url=None, redoc_url=None)

    # Rejects other Host names: the DNS-rebinding defence. Added before the logger below, so the
    # logger wraps it (the last middleware added runs first) and refusals are logged too.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(LOOPBACK_HOSTS))

    @app.middleware("http")
    async def log_and_harden(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        started = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception as exc:
            # Not re-raised: a traceback (e.g. a validation error) could quote document text.
            request_log.error("unhandled %s", type(exc).__name__)
            response = JSONResponse({"detail": "internal error"}, status_code=500)
        response.headers.update(SECURITY_HEADERS)
        route = request.scope.get("route")
        is_static = request.url.path.startswith("/static/") and response.status_code < 400
        request_log.info(
            "%s %s %d %.0fms",
            request.method,
            getattr(route, "path", "/static" if is_static else "<unmatched>"),
            response.status_code,
            (time.perf_counter() - started) * 1000,
        )
        return response

    @app.exception_handler(ToolError)
    async def tool_error(_: Request, exc: ToolError) -> JSONResponse:
        status = _STATUS_BY_CODE.get(exc.code or "")
        if status is None:
            return JSONResponse({"detail": "the case server could not do that"}, status_code=502)
        return JSONResponse({"detail": exc.message}, status_code=status)

    @app.exception_handler(SessionUnavailableError)
    async def unavailable(_: Request, __: SessionUnavailableError) -> JSONResponse:
        return JSONResponse({"detail": "case server unavailable"}, status_code=503)

    @app.exception_handler(OutputFormatError)
    @app.exception_handler(ValidationError)
    async def bad_tool_output(_: Request, __: Exception) -> JSONResponse:
        request_log.error("tool output did not match the response model")
        return JSONResponse({"detail": "unexpected answer from the case server"}, status_code=502)

    _add_routes(app)
    # Serves files under STATIC_DIR only; StaticFiles refuses paths that climb out of it.
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    return app


def _add_routes(app: FastAPI) -> None:
    json_only = [Depends(require_json)]

    # HEAD too, so `curl -I` can show the headers.
    @app.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
    async def page() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/health")
    async def health(client: Client) -> models.Health:
        return models.Health(status="ok", tools=await client.list_tools())

    @app.get("/documents")
    async def documents(client: Client) -> models.DocumentList:
        return models.DocumentList.model_validate(await client.call("list_documents", {}))

    @app.get("/documents/{doc_id}")
    async def document(
        client: Client, doc_id: DocIdPath, page: Annotated[int, Query(ge=1)] = 1
    ) -> models.DocumentPage:
        args: dict[str, Any] = {"doc_id": doc_id, "page": page}
        return models.DocumentPage.model_validate(await client.call("read_document", args))

    @app.get("/documents/{doc_id}/events")
    async def events(client: Client, doc_id: DocIdPath) -> models.Events:
        result = await client.call("extract_events", {"doc_id": doc_id})
        return models.Events.model_validate(result)

    @app.post("/search", dependencies=json_only)
    async def search(client: Client, body: models.SearchRequest) -> models.SearchResults:
        result = await client.call("search_documents", {"query": body.q})
        return models.SearchResults.model_validate(result)

    @app.post("/chronology")
    async def chronology(client: Client) -> models.Chronology:
        return models.Chronology.model_validate(await client.call("build_chronology", {}))

    @app.post("/chronology/rows")
    async def chronology_rows(client: Client) -> models.ChronologyRows:
        return build_rows(await client.call("build_chronology", {}))

    @app.post("/people/timeline", dependencies=json_only)
    async def timeline(client: Client, body: models.PersonRequest) -> models.PersonTimeline:
        result = await client.call("person_timeline", {"person": body.name})
        return models.PersonTimeline.model_validate(result)


app = create_app()
