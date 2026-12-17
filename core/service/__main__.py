"""Run the index service: python -m core.service [--no-sync]"""

import sys

import config
from core.service.app import IndexServer
from core.service.host import IndexHost


def main() -> int:
    try:
        server = IndexServer(IndexHost())
    except OSError as exc:
        print(f"index service cannot bind {config.INDEX_SERVICE_HOST}:{config.INDEX_SERVICE_PORT}: {exc}")
        return 1
    server.index.start(initial_reindex="--no-sync" not in sys.argv)
    print(f"index service on http://{config.INDEX_SERVICE_HOST}:{server.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        server.index.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
