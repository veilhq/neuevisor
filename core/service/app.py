"""HTTP front of the index service: JSON over loopback with Host and Origin checks."""

import json
import socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import config
from core.index.constants import logger
from core.service.guard import check_request
from core.service.host import IndexHost, RequestError

MAX_BODY_BYTES = 65536
SEARCH_FIELDS = ("tags", "doc_type", "project", "source_type")
TUNING_FIELDS = ("recency_boost", "one_per_doc")


class IndexServer(ThreadingHTTPServer):
    """Loopback-only server that refuses to share its port."""

    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, host: IndexHost, port: int | None = None):
        self.index = host
        super().__init__((config.INDEX_SERVICE_HOST, config.INDEX_SERVICE_PORT if port is None else port),
                         Handler)

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    @property
    def port(self) -> int:
        return self.server_address[1]


class Handler(BaseHTTPRequestHandler):
    server: IndexServer
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        logger.info("http %s", fmt % args)

    def _send(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _guarded(self) -> bool:
        reason = check_request(self.headers, self.server.port)
        if reason:
            self.close_connection = True
            self._send(403, {"error": reason})
        return reason is None

    def _body(self) -> dict:
        if (self.headers.get("Content-Type") or "").split(";")[0].strip().lower() != "application/json":
            raise RequestError("content type must be application/json")
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise RequestError("bad content length") from None
        if length > MAX_BODY_BYTES:
            raise RequestError("body too large")
        try:
            data = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            raise RequestError("body is not valid JSON") from None
        if not isinstance(data, dict):
            raise RequestError("body must be a JSON object")
        return data

    def do_GET(self):
        if not self._guarded():
            return
        if self.path == "/health":
            self._send(200, self.server.index.health())
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        if not self._guarded():
            return
        host = self.server.index
        try:
            if self.path in ("/search", "/keyword"):
                data = self._body()
                filters = {k: data[k] for k in SEARCH_FIELDS if k in data}
                mode = "keyword" if self.path == "/keyword" else data.get("mode", "auto")
                tuning = {k: data[k] for k in TUNING_FIELDS if k in data}
                self._send(200, host.search(data.get("query"), data.get("top_k", 5), mode, tuning, **filters))
            elif self.path == "/related":
                data = self._body()
                self._send(200, host.related(data.get("path"), data.get("top_k", 5)))
            elif self.path == "/reindex":
                data = self._body()
                paths = data.get("paths")
                if paths is not None and not isinstance(paths, list):
                    raise RequestError("paths must be a list")
                self._send(200, host.reindex(paths, bool(data.get("force"))))
            else:
                self._send(404, {"error": "not found"})
        except RequestError as exc:
            self.close_connection = True
            self._send(400, {"error": str(exc)})
        except Exception as exc:  # noqa: BLE001 - never leak a traceback to the client
            logger.error("request failed: %s", exc)
            self._send(500, {"error": "internal error"})

    def do_PUT(self):
        if self._guarded():
            self.close_connection = True
            self._send(405, {"error": "method not allowed"})

    do_DELETE = do_PATCH = do_OPTIONS = do_PUT
