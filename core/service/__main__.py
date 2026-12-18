"""Run the index service and its visor MCP endpoint: python -m core.service [--no-sync]"""

import atexit
import json
import os
import sys

import config
from core.service.app import IndexServer
from core.service.host import IndexHost


def write_lock(port: int) -> None:
    """Record this process as the running service."""
    config.VISOR_LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
    info = {"pid": os.getpid(), "port": port, "mcp": f"http://{config.INDEX_SERVICE_HOST}:{port}/mcp"}
    config.VISOR_LOCK_FILE.write_text(json.dumps(info), encoding="utf-8")


def remove_lock() -> None:
    """Remove the lock only when this process wrote it."""
    try:
        if json.loads(config.VISOR_LOCK_FILE.read_text(encoding="utf-8")).get("pid") != os.getpid():
            return
    except (OSError, ValueError, AttributeError):
        return
    config.VISOR_LOCK_FILE.unlink(missing_ok=True)


def main() -> int:
    try:
        server = IndexServer(IndexHost())
    except OSError as exc:
        print(f"index service cannot bind {config.INDEX_SERVICE_HOST}:{config.INDEX_SERVICE_PORT}: {exc}")
        return 1
    write_lock(server.port)
    atexit.register(remove_lock)
    from core.docs import catalog
    catalog.rebuild_index()
    catalog.start_watcher()
    server.index.start(initial_reindex="--no-sync" not in sys.argv)
    print(f"index service on http://{config.INDEX_SERVICE_HOST}:{server.port} (MCP at /mcp)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        server.index.close()
        remove_lock()
    return 0


if __name__ == "__main__":
    sys.exit(main())
