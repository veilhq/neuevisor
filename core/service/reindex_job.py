"""A reindex run on a background thread, so the window keeps answering while the service works."""

import threading

from core.service import client

_lock = threading.Lock()
_state = {"running": False, "result": None, "error": ""}


def _run():
    try:
        result = client.reindex()
        update = {"result": {k: result.get(k) for k in ("indexed", "skipped", "removed", "chunks") if k in result}, "error": ""}
    except (OSError, ValueError, client.ServiceError) as exc:
        update = {"result": None, "error": str(exc)[:200]}
    with _lock:
        _state.update(update, running=False)


def start() -> dict:
    """Begin a reindex; {'started': False, 'reason': ...} when one is running or the service is offline."""
    with _lock:
        if _state["running"]:
            return {"started": False, "reason": "running"}
        _state.update(running=True, result=None, error="")
    try:
        client.health(timeout=2.0)
    except (OSError, ValueError, client.ServiceError):
        with _lock:
            _state["running"] = False
        return {"started": False, "reason": "offline"}
    threading.Thread(target=_run, daemon=True).start()
    return {"started": True, "reason": ""}


def status() -> dict:
    with _lock:
        return dict(_state)
