"""Minimal stdlib client for the index service."""

import json
import socket
import urllib.error
import urllib.request

import config


CONNECT_PROBE_SECONDS = 0.08


class ServiceError(RuntimeError):
    """The service answered with an error status."""


def _call(method: str, path: str, payload: dict | None = None, port: int | None = None,
          timeout: float = 60.0) -> dict:
    target = (config.INDEX_SERVICE_HOST, config.INDEX_SERVICE_PORT if port is None else port)
    # A closed loopback port takes about 2 s to refuse on Windows; probe briefly so an offline service fails fast.
    socket.create_connection(target, timeout=min(timeout, CONNECT_PROBE_SECONDS)).close()
    url = f"http://{target[0]}:{target[1]}{path}"
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(url, data=data, method=method,
                                     headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as exc:
        raise ServiceError(f"{exc.code}: {exc.read().decode('utf-8', 'replace')}") from None


def health(port: int | None = None, timeout: float = 60.0) -> dict:
    return _call("GET", "/health", port=port, timeout=timeout)


def search(query: str, top_k: int = 5, port: int | None = None, timeout: float = 60.0, **filters) -> dict:
    return _call("POST", "/search", {"query": query, "top_k": top_k, **filters}, port, timeout=timeout)


def keyword(query: str, top_k: int = 5, port: int | None = None, timeout: float = 60.0, **filters) -> dict:
    return _call("POST", "/keyword", {"query": query, "top_k": top_k, **filters}, port, timeout=timeout)


def related(path: str, top_k: int = 5, port: int | None = None, timeout: float = 60.0) -> dict:
    return _call("POST", "/related", {"path": path, "top_k": top_k}, port, timeout=timeout)


def reindex(paths: list | None = None, force: bool = False, port: int | None = None) -> dict:
    return _call("POST", "/reindex", {"paths": paths, "force": force}, port, timeout=3600.0)
