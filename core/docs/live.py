"""Batch watcher changes into one window update once the files go quiet."""

import threading
import time

HOLD_SECONDS = 3.0
MAX_HOLD_SECONDS = 15.0
_listeners: list = []


def add_change_listener(fn) -> None:
    """Call fn(rel_path) after the watcher applies a change to the catalog."""
    _listeners.append(fn)


def emit_change(rel_path) -> None:
    for fn in list(_listeners):
        try:
            fn(rel_path)
        except Exception:  # noqa: BLE001 - a listener failure must never stop the watcher
            pass


class ChangeBatcher:
    """Collect changed paths; flush after hold seconds of quiet, never later than max_hold after the first."""

    def __init__(self, flush, hold: float = HOLD_SECONDS, max_hold: float = MAX_HOLD_SECONDS):
        self._flush = flush
        self._hold = hold
        self._max_hold = max_hold
        self._lock = threading.Lock()
        self._paths: list[str] = []
        self._first_at: float | None = None
        self._timer: threading.Timer | None = None

    def add(self, rel_path: str) -> None:
        with self._lock:
            now = time.monotonic()
            if self._first_at is None:
                self._first_at = now
            if rel_path not in self._paths:
                self._paths.append(rel_path)
            if self._timer is not None:
                self._timer.cancel()
            wait = max(0.0, min(self._hold, self._max_hold - (now - self._first_at)))
            self._timer = threading.Timer(wait, self._fire)
            self._timer.daemon = True
            self._timer.start()

    def _fire(self) -> None:
        with self._lock:
            paths, self._paths, self._first_at, self._timer = self._paths, [], None, None
        if paths:
            self._flush(paths)
