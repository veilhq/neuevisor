"""How tools reach the index: through the service, else read-only keyword search. Never loads a model."""

import threading

from core.index.corpus import is_indexable
from core.index.readonly import ReadOnlyIndex
from core.service import client

_engine = None


def use_engine(engine) -> None:
    """Serve searches from an in-process engine (tests only); None restores the service path."""
    global _engine
    _engine = engine


def search(query: str, top_k: int = 5, **options) -> list[dict]:
    """Hybrid search via the index service; keyword and exact-ID search when it is unreachable."""
    if _engine is not None:
        return _engine.search(query, top_k=top_k, **options)
    try:
        return client.search(query, top_k, **options)["hits"]
    except (OSError, ValueError, KeyError, client.ServiceError):
        options = {k: v for k, v in options.items() if k not in ("recency_boost", "one_per_doc")}
        reader = ReadOnlyIndex()
        try:
            return reader.search(query, top_k=top_k, **options)
        finally:
            reader.close()


def notify_changed(rel_path: str) -> None:
    """Tell the service a document changed or was deleted; best effort, the next service start syncs anyway."""
    if not is_indexable(rel_path):
        return

    def send():
        try:
            client.reindex([rel_path])
        except (OSError, ValueError, client.ServiceError):
            pass

    threading.Thread(target=send, daemon=True).start()
