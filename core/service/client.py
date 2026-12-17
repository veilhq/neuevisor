"""Minimal stdlib client for the index service."""

import json
import urllib.error
import urllib.request

import config


class ServiceError(RuntimeError):
    """The service answered with an error status."""


def _call(method: str, path: str, payload: dict | None = None, port: int | None = None,
          timeout: float = 60.0) -> dict:
    url = f"http://{config.INDEX_SERVICE_HOST}:{config.INDEX_SERVICE_PORT if port is None else port}{path}"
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


def search(query: str, top_k: int = 5, port: int | None = None, **filters) -> dict:
    return _call("POST", "/search", {"query": query, "top_k": top_k, **filters}, port)


def keyword(query: str, top_k: int = 5, port: int | None = None, **filters) -> dict:
    return _call("POST", "/keyword", {"query": query, "top_k": top_k, **filters}, port)


def related(path: str, top_k: int = 5, port: int | None = None, timeout: float = 60.0) -> dict:
    return _call("POST", "/related", {"path": path, "top_k": top_k}, port, timeout=timeout)


def reindex(paths: list | None = None, force: bool = False, port: int | None = None) -> dict:
    return _call("POST", "/reindex", {"paths": paths, "force": force}, port, timeout=3600.0)
