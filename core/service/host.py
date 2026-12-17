"""Owns the engine, the model load and the choice between semantic and keyword search."""

import threading
import time

from core.index.constants import logger
from core.index.corpus import is_indexable
from core.index.engine import HyperspaceRAG
from core.index.readonly import ReadOnlyIndex
from core.service.related import related_by_vectors, related_by_words

MAX_QUERY_CHARS = 2000
MAX_TOP_K = 50
MAX_PATHS = 200


class RequestError(ValueError):
    """A request the service refuses with a 400."""


def _clean_path(value) -> str:
    if not isinstance(value, str) or not value or value.startswith(("/", "\\")) or ":" in value:
        raise RequestError("invalid path")
    parts = value.replace("\\", "/").split("/")
    if ".." in parts or not is_indexable(value):
        raise RequestError("invalid path")
    return "/".join(parts)


class IndexHost:
    """Single owner of the models and the writable index inside the service process."""

    def __init__(self, rag: HyperspaceRAG | None = None):
        self.rag = rag or HyperspaceRAG()
        self.reader = ReadOnlyIndex(self.rag.db_path)
        self.state = "starting"
        self.error: str | None = None
        self.last_reindex: dict | None = None
        self._read_lock = threading.Lock()
        self._work_lock = threading.Lock()
        self._busy = False

    def start(self, load_models: bool = True, initial_reindex: bool = True) -> threading.Thread:
        """Open the index, then load the models and sync it in the background."""
        _ = self.rag.db
        self.state = "loading"
        self._busy = initial_reindex  # keyword path until the first sync ends
        thread = threading.Thread(target=self._warm, args=(load_models, initial_reindex), daemon=True)
        thread.start()
        return thread

    def _warm(self, load_models: bool, initial_reindex: bool) -> None:
        try:
            if load_models:
                _ = self.rag.model
                _ = self.rag.reranker
            self.state = "ready"
            self._busy = initial_reindex
            if initial_reindex:
                self.reindex()
        except Exception as exc:  # noqa: BLE001 - a failed load must leave keyword search up
            self.state = "failed"
            self._busy = False
            self.error = f"{type(exc).__name__}: {exc}"
            logger.error("model load failed: %s", self.error)

    def semantic_ready(self) -> bool:
        return self.state == "ready" and not self._busy

    def health(self) -> dict:
        info = {"state": self.state, "semantic": self.semantic_ready(), "indexing": self._busy,
                "error": self.error, "last_reindex": self.last_reindex}
        with self._read_lock:
            info["chunks"] = 0 if not self.reader.available else self._count()
        return info

    def _count(self) -> int:
        try:
            return self.reader.db.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
        except Exception:  # noqa: BLE001 - unreadable counts as empty
            return 0

    def search(self, query, top_k=5, mode="auto", tuning=None, **filters) -> dict:
        """Semantic search when the models are ready, else keyword and exact-ID search."""
        if not isinstance(query, str) or not query.strip() or len(query) > MAX_QUERY_CHARS:
            raise RequestError("query must be 1 to %d characters" % MAX_QUERY_CHARS)
        if mode not in ("auto", "keyword"):
            raise RequestError("mode must be auto or keyword")
        if not isinstance(top_k, int) or isinstance(top_k, bool) or not 1 <= top_k <= MAX_TOP_K:
            raise RequestError("top_k must be 1 to %d" % MAX_TOP_K)
        tuning = tuning or {}
        if not all(isinstance(v, bool) for v in tuning.values()):
            raise RequestError("recency_boost and one_per_doc must be booleans")
        start = time.perf_counter()
        use_semantic = mode == "auto" and self.semantic_ready()
        with self._read_lock:
            if use_semantic:
                hits = self.rag.search(query, top_k=top_k, **filters, **tuning)
            else:
                hits = self.reader.search(query, top_k=top_k, **filters)
        return {"mode": "semantic" if use_semantic else "keyword", "state": self.state,
                "elapsed_ms": round((time.perf_counter() - start) * 1000, 2), "hits": hits}

    def related(self, path, top_k=5) -> dict:
        """Documents closest to one document: stored chunk vectors when ready, else shared words."""
        rel = _clean_path(path)
        if not isinstance(top_k, int) or isinstance(top_k, bool) or not 1 <= top_k <= MAX_TOP_K:
            raise RequestError("top_k must be 1 to %d" % MAX_TOP_K)
        use_semantic = self.semantic_ready()
        with self._read_lock:
            hits = related_by_vectors(self.rag, rel, top_k) if use_semantic else []
            if not hits:
                use_semantic = False
                hits = related_by_words(self.reader, rel, top_k)
        return {"mode": "semantic" if use_semantic else "keyword", "state": self.state, "hits": hits}

    def reindex(self, paths: list | None = None, force: bool = False) -> dict:
        """Sync the index by content hash; with paths, only those documents."""
        cleaned = [_clean_path(p) for p in paths[:MAX_PATHS]] if paths is not None else None
        if not self._work_lock.acquire(blocking=False):
            return {"status": "already_running"}
        self._busy = True
        try:
            if cleaned is None:
                result = self.rag.reindex_changed(force=force)
            else:
                written = sum(self.rag.index_document(p, force=force) for p in cleaned)
                result = {"status": "ok", "documents": len(cleaned), "chunks_written": written}
            self.last_reindex = result
            return result
        finally:
            self._busy = False
            self._work_lock.release()

    def close(self) -> None:
        self.reader.close()
        self.rag.close()
