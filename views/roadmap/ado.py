"""Minimal Azure DevOps client: Entra token from the az CLI (or ADO_PAT), read-only calls."""

import base64
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from urllib.parse import quote

import requests

RESOURCE_ID = "499b84ac-1321-427f-aa17-267ca6975798"
API_VERSION = "7.1"
TOKEN_SKEW = 300
TOKEN_FALLBACK_TTL = 1800
AZ_TIMEOUT = 60
HTTP_TIMEOUT = (5, 30)

_cache = {"token": None, "expires_at": 0.0}
_lock = threading.Lock()


class AdoError(Exception):
    """Authentication or configuration problem; the message is safe to show the reader."""


def find_az():
    """The Azure CLI executable, or None when it is not on PATH."""
    if sys.platform.startswith("win"):
        return shutil.which("az.cmd") or shutil.which("az")
    return shutil.which("az")


def _run_az(az_path):
    kwargs = {"stderr": subprocess.PIPE, "stdin": subprocess.DEVNULL, "text": True, "timeout": AZ_TIMEOUT}
    if sys.platform.startswith("win"):
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    args = [az_path, "account", "get-access-token", "--resource", RESOURCE_ID, "-o", "json"]
    try:
        return json.loads(subprocess.check_output(args, **kwargs))
    except subprocess.TimeoutExpired as exc:
        raise AdoError("Azure CLI timed out acquiring a token.") from exc
    except subprocess.CalledProcessError as exc:
        raise AdoError("Azure CLI could not acquire a token. Run 'az login'.") from exc
    except (OSError, ValueError) as exc:
        raise AdoError("Azure CLI did not return a usable token.") from exc


def entra_token(force=False) -> str:
    """A cached bearer token for Azure DevOps from the az CLI session."""
    with _lock:
        now = time.time()
        if not force and _cache["token"] and now < _cache["expires_at"]:
            return _cache["token"]
        az_path = find_az()
        if not az_path:
            raise AdoError("Azure CLI ('az') not found on PATH. Install it and run 'az login'.")
        data = _run_az(az_path)
        token = data.get("accessToken") if isinstance(data, dict) else None
        if not token:
            raise AdoError("Azure CLI response contained no access token.")
        try:
            expires = float(data.get("expires_on"))
        except (TypeError, ValueError):
            expires = now + TOKEN_FALLBACK_TTL
        _cache["token"], _cache["expires_at"] = token, max(now + 60, expires - TOKEN_SKEW)
        return token


def auth_header(force=False) -> str:
    """Authorization header value: az Entra token when az exists, else the ADO_PAT env var."""
    if find_az():
        return "Bearer " + entra_token(force)
    pat = os.environ.get("ADO_PAT", "").strip()
    if pat:
        return "Basic " + base64.b64encode((":" + pat).encode()).decode()
    raise AdoError("No Azure CLI on PATH and no ADO_PAT set; live progress needs one of them.")


class Client:
    """Read-only Azure DevOps REST calls for one organization."""

    def __init__(self, org, session=None, header_source=auth_header):
        if not org or "/" in org:
            raise AdoError("The ADO organization is not configured.")
        self.base = "https://dev.azure.com/" + quote(org, safe="")
        self.session = session or requests.Session()
        self._header = header_source
        self.session.headers["Authorization"] = self._header()

    def _send(self, method, path, **kwargs):
        url = "%s/%s" % (self.base, path)
        params = dict(kwargs.pop("params", None) or {}, **{"api-version": API_VERSION})
        resp = self.session.request(method, url, params=params, timeout=HTTP_TIMEOUT, **kwargs)
        if resp.status_code == 401:
            self.session.headers["Authorization"] = self._header(True)
            resp = self.session.request(method, url, params=params, timeout=HTTP_TIMEOUT, **kwargs)
        resp.raise_for_status()
        return resp.json()

    def team_iterations(self, project, team):
        return self._send("GET", "%s/%s/_apis/work/teamsettings/iterations" % (quote(project), quote(team))).get("value", [])

    def query_ids(self, project, wiql, top):
        data = self._send("POST", "%s/_apis/wit/wiql" % quote(project), params={"$top": str(top)}, json={"query": wiql})
        return [wi["id"] for wi in data.get("workItems", [])]

    def work_items(self, project, ids, fields):
        if not ids:
            return []
        params = {"ids": ",".join(str(i) for i in ids), "fields": ",".join(fields)}
        return self._send("GET", "%s/_apis/wit/workitems" % quote(project), params=params).get("value", [])
