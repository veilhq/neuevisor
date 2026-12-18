"""HTTP front of the index service: JSON routes and the visor MCP endpoint over loopback, behind Host and Origin checks."""

import json
import socket
import threading
from functools import partial

import anyio
import uvicorn
from starlette.datastructures import Headers
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import JSONResponse

import config
from core.index.constants import logger
from core.service.guard import check_request
from core.service.host import IndexHost, RequestError
from core.service.visor import build_visor

MAX_BODY_BYTES = 65536
SEARCH_FIELDS = ("tags", "doc_type", "project", "source_type")
TUNING_FIELDS = ("recency_boost", "one_per_doc")
POST_ROUTES = ("/search", "/keyword", "/related", "/reindex")
SHUTDOWN_GRACE_SECONDS = 2


def _json(status: int, payload: dict, close: bool = False) -> JSONResponse:
    headers = {"Cache-Control": "no-store", **({"Connection": "close"} if close else {})}
    return JSONResponse(payload, status_code=status, headers=headers)


def _dispatch(host: IndexHost, path: str, data: dict) -> dict:
    """Run one JSON route on a worker thread."""
    if path in ("/search", "/keyword"):
        filters = {k: data[k] for k in SEARCH_FIELDS if k in data}
        mode = "keyword" if path == "/keyword" else data.get("mode", "auto")
        tuning = {k: data[k] for k in TUNING_FIELDS if k in data}
        return host.search(data.get("query"), data.get("top_k", 5), mode, tuning, **filters)
    if path == "/related":
        return host.related(data.get("path"), data.get("top_k", 5))
    paths = data.get("paths")
    if paths is not None and not isinstance(paths, list):
        raise RequestError("paths must be a list")
    return host.reindex(paths, bool(data.get("force")))


async def _body(request: Request) -> dict:
    if (request.headers.get("Content-Type") or "").split(";")[0].strip().lower() != "application/json":
        raise RequestError("content type must be application/json")
    try:
        length = int(request.headers.get("Content-Length") or 0)
    except ValueError:
        raise RequestError("bad content length") from None
    if length > MAX_BODY_BYTES:
        raise RequestError("body too large")
    raw = await request.body()
    if len(raw) > MAX_BODY_BYTES:
        raise RequestError("body too large")
    try:
        data = json.loads(raw or b"{}")
    except ValueError:
        raise RequestError("body is not valid JSON") from None
    if not isinstance(data, dict):
        raise RequestError("body must be a JSON object")
    return data


class Guard:
    """ASGI wrapper that refuses any HTTP request whose Host or Origin does not name this service."""

    def __init__(self, app, port: int):
        self.app = app
        self.port = port

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            reason = check_request(Headers(scope=scope), self.port)
            if reason:
                await _json(403, {"error": reason}, close=True)(scope, receive, send)
                return
        await self.app(scope, receive, send)


def build_app(host: IndexHost, port: int):
    """The visor MCP app at /mcp plus the JSON index routes, wrapped in the guard."""
    visor = build_visor(host)

    @visor.custom_route("/health", methods=["GET"])
    async def health(request: Request):
        return _json(200, await anyio.to_thread.run_sync(host.health))

    async def post(request: Request):
        try:
            data = await _body(request)
            result = await anyio.to_thread.run_sync(partial(_dispatch, host, request.url.path, data))
            return _json(200, result)
        except RequestError as exc:
            return _json(400, {"error": str(exc)}, close=True)
        except Exception as exc:  # noqa: BLE001 - never leak a traceback to the client
            logger.error("request failed: %s", exc)
            return _json(500, {"error": "internal error"})

    for path in POST_ROUTES:
        visor.custom_route(path, methods=["POST"])(post)

    async def http_error(request: Request, exc: HTTPException):
        message = "not found" if exc.status_code == 404 else (
            "method not allowed" if exc.status_code == 405 else str(exc.detail).lower())
        return _json(exc.status_code, {"error": message}, close=exc.status_code == 405)

    app = visor.streamable_http_app()
    app.add_exception_handler(HTTPException, http_error)
    return Guard(app, port)


class IndexServer:
    """Loopback-only server that refuses to share its port; binds on construction like a socketserver."""

    def __init__(self, host: IndexHost, port: int | None = None):
        self.index = host
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            sock.bind((config.INDEX_SERVICE_HOST, config.INDEX_SERVICE_PORT if port is None else port))
            sock.listen(128)
        except OSError:
            sock.close()
            raise
        self.socket = sock
        self.port = sock.getsockname()[1]
        self.app = build_app(host, self.port)
        self._uvicorn = uvicorn.Server(uvicorn.Config(
            self.app, log_config=None, log_level="warning", access_log=False, lifespan="on",
            timeout_graceful_shutdown=SHUTDOWN_GRACE_SECONDS))
        self._idle = threading.Event()
        self._idle.set()

    def serve_forever(self) -> None:
        self._idle.clear()
        try:
            self._uvicorn.run(sockets=[self.socket])
        finally:
            self._idle.set()

    def shutdown(self) -> None:
        """Ask the server to stop and wait for serve_forever to return."""
        self._uvicorn.should_exit = True
        self._idle.wait()

    def server_close(self) -> None:
        self.socket.close()
