"""Saved view state (zoom, width, last document, last-opened times) in the per-user data folder."""

import json
import threading

import config

STATE_KEYS = {"zoom": int, "narrow": bool, "doc": str, "seen": dict}
SEEN_MAX = 50
_lock = threading.Lock()


def _clean_seen(seen: dict) -> dict:
    """Last-opened times by path, newest 50 kept."""
    good = {k: v for k, v in seen.items() if isinstance(k, str) and len(k) < 400 and isinstance(v, int) and not isinstance(v, bool)}
    return dict(sorted(good.items(), key=lambda kv: kv[1], reverse=True)[:SEEN_MAX])


def load() -> dict:
    """The saved state, limited to known keys of the right type."""
    try:
        data = json.loads(config.UI_STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {k: data[k] for k, t in STATE_KEYS.items() if isinstance(data.get(k), t)} if isinstance(data, dict) else {}


def save(values) -> bool:
    """Merge the valid keys of values into the saved state; False when values is not a dict."""
    if not isinstance(values, dict):
        return False
    with _lock:
        state = load()
        for key, kind in STATE_KEYS.items():
            if key in values and isinstance(values[key], kind) and not (kind is int and isinstance(values[key], bool)):
                state[key] = _clean_seen(values[key]) if key == "seen" else values[key]
        config.STATE_DIR.mkdir(parents=True, exist_ok=True)
        config.UI_STATE_FILE.write_text(json.dumps(state), encoding="ascii")
    return True


def read_mermaid() -> str:
    """The vendored Mermaid script text."""
    return config.MERMAID_FILE.read_text(encoding="utf-8")
