"""Host and Origin checks for the index service."""

LOOPBACK_NAMES = ("127.0.0.1", "localhost")


def own_hosts(port: int) -> set[str]:
    """Host header values that name this service."""
    return {f"{name}:{port}" for name in LOOPBACK_NAMES}


def own_origins(port: int) -> set[str]:
    """Origin header values that name this service."""
    return {f"http://{name}:{port}" for name in LOOPBACK_NAMES}


def check_request(headers, port: int) -> str | None:
    """Return None when the request may proceed, else the reason it is refused.

    Host must always be this service. Origin may be absent (non-browser clients)
    but, when present, must be this service too; the literal value null is refused.
    """
    host = (headers.get("Host") or "").strip().lower()
    if host not in own_hosts(port):
        return "host not allowed"
    origin = headers.get("Origin")
    if origin is not None and origin.strip().lower() not in own_origins(port):
        return "origin not allowed"
    return None
