"""Process-level helpers for the window: the index service and the shared theme watcher."""

import json
import subprocess
import sys
import threading
import time

import config
from core.service import client
from core.ui import palette

DETACHED = 0x00000008 | 0x00000200 | 0x08000000  # detached, new process group, no console window
POLL_SECONDS = 2


def ensure_index_service() -> bool:
    """Start the index service on its own port when nothing answers there; True when one was started."""
    try:
        client.health(timeout=1.0)
        return False
    except (OSError, ValueError, client.ServiceError):
        pass
    flags = DETACHED if sys.platform == "win32" else 0
    subprocess.Popen([sys.executable, "-m", "core.service"], cwd=config.APP_DIR, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
    return True


def start_theme_watcher(window, prefs_file=None) -> threading.Thread:
    """Poll the shared preferences file every two seconds and push palette changes to the page."""
    path = prefs_file or config.HYPERVISOR_PREFERENCES_FILE

    def mtime():
        try:
            return path.stat().st_mtime
        except OSError:
            return 0

    def watch():
        last = mtime()
        while True:
            time.sleep(POLL_SECONDS)
            now = mtime()
            if now == last:
                continue
            last = now
            try:
                window.evaluate_js("if(window.applyAccent)window.applyAccent(" + json.dumps(palette.read_palette(path)) + ")")
            except Exception:  # noqa: BLE001 - the window may be closing
                return

    thread = threading.Thread(target=watch, daemon=True)
    thread.start()
    return thread
