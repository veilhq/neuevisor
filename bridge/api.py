"""The JS bridge: path-checked reads for the shell. It holds no logic of its own."""

import webbrowser

from core.docs.safe_path import PathRejected
from core.render import reader
from core.service import client
from core.ui import palette, state

URL_SCHEMES = ("http://", "https://")


class NeuevisorAPI:
    """Methods the shell calls through pywebview. Every path argument is checked against the workspace root."""

    def list_docs(self) -> list:
        return reader.list_documents()

    def open_doc(self, path) -> dict:
        try:
            doc = reader.open_document(path)
        except PathRejected as exc:
            return {"error": str(exc), "path": path if isinstance(path, str) else ""}
        if "error" not in doc:
            doc["related"] = reader.related_documents(doc["path"])
        return doc

    def reindex_status(self) -> dict:
        try:
            info = client.health(timeout=3.0)
        except (OSError, ValueError, client.ServiceError):
            return {"state": "offline", "semantic": False, "indexing": False, "chunks": 0, "last_reindex": None}
        return {k: info.get(k) for k in ("state", "semantic", "indexing", "chunks", "last_reindex")}

    def get_accent(self) -> dict:
        return palette.read_palette()

    def mermaid_source(self) -> str:
        return state.read_mermaid()

    def open_external(self, url) -> bool:
        if not isinstance(url, str) or not url.lower().startswith(URL_SCHEMES) or len(url) > 2000:
            return False
        return bool(webbrowser.open(url))

    def get_ui_state(self) -> dict:
        return state.load()

    def set_ui_state(self, values) -> bool:
        return state.save(values)
