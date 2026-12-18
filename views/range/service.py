"""Fetch range monitoring, active sessions and active classrooms; the token lives in memory only."""

from urllib.parse import urlparse

import requests

from core.log import get_logger
from views import settings

logger = get_logger("neuevisor")

PATHS = {
    "monitoring": "/api/logs/analytics/range-monitoring/",
    "sessions": "/api/logs/analytics/active-sessions/",
    "classrooms": "/api/logs/analytics/active-classrooms/",
}
TIMEOUT = (5, 10)
COOKIE = "access_token"

_state = {"session": None, "env": None}


def _new_session():
    return requests.Session()


def connect(token, env, session_factory=None) -> dict:
    """Seed the session cookie for the chosen environment; the token is never stored elsewhere."""
    token = token.strip() if isinstance(token, str) else ""
    base = settings.range_environments().get(env)
    if base is None:
        return {"ok": False, "error": "Unknown environment."}
    if not token:
        return {"ok": False, "error": "Empty token."}
    session = (session_factory or _new_session)()
    session.cookies.set(COOKIE, token, domain=urlparse(base).hostname, path="/")
    clear()
    _state["session"], _state["env"] = session, env
    logger.info("range: session seeded for env=%s", env)
    return {"ok": True}


def clear() -> dict:
    session = _state["session"]
    if session is not None:
        try:
            session.close()
        except Exception:  # noqa: BLE001 - closing is best effort
            pass
    _state["session"], _state["env"] = None, None
    return {"ok": True}


def status() -> dict:
    """Environments, and whether a session exists; never the token."""
    connected = _state["session"] is not None
    return {"ok": True, "connected": connected, "env": _state["env"] if connected else None,
            "environments": sorted(settings.range_environments())}


def _fetch(key):
    session = _state["session"]
    base = settings.range_environments().get(_state["env"])
    if session is None or base is None:
        return {"ok": False, "reason": "no_token"}
    try:
        resp = session.get(base + PATHS[key], timeout=TIMEOUT)
    except requests.exceptions.RequestException as exc:
        logger.warning("range: %s request failed: %s", key, type(exc).__name__)
        return {"ok": False, "reason": "network_error"}
    if resp.status_code == 401:
        clear()
        return {"ok": False, "reason": "auth_expired"}
    if resp.status_code != 200:
        logger.warning("range: %s returned status %s", key, resp.status_code)
        return {"ok": False, "reason": "server_error", "status": resp.status_code}
    try:
        data = resp.json()
    except ValueError:
        return {"ok": False, "reason": "server_error"}
    if not isinstance(data, dict):
        return {"ok": False, "reason": "server_error"}
    if data.get("success"):
        return {"ok": True, "content": data.get("content") or {}}
    return {"ok": False, "reason": data.get("reason") or "server_error", "message": data.get("message")}


def refresh() -> dict:
    """Monitoring, sessions and classrooms in one call; a monitoring failure fails the call."""
    monitoring = _fetch("monitoring")
    if not monitoring["ok"]:
        return monitoring
    out = {"ok": True, "env": _state["env"], "monitoring": monitoring["content"]}
    for key in ("sessions", "classrooms"):
        part = _fetch(key)
        if not part["ok"] and part["reason"] == "auth_expired":
            return part
        out[key] = part.get("content") if part["ok"] else None
    return out
