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


def start_theme_watcher(window, prefs_file=None, own_file=None) -> threading.Thread:
    """Poll the shared preferences and Neuevisor's own file every two seconds; push palette changes to the page."""
    paths = (prefs_file or config.HYPERVISOR_PREFERENCES_FILE, own_file or config.PREFERENCES_FILE)

    def stamp():
        out = []
        for path in paths:
            try:
                out.append(path.stat().st_mtime_ns)
            except OSError:
                out.append(0)
        return tuple(out)

    def watch():
        last = stamp()
        while True:
            time.sleep(POLL_SECONDS)
            now = stamp()
            if now == last:
                continue
            last = now
            try:
                pal = json.dumps(palette.read_palette(paths[0], paths[1]))
                window.evaluate_js("if(window.applyAccent)window.applyAccent(" + pal + ")")
            except Exception:  # noqa: BLE001 - the window may be closing
                return

    thread = threading.Thread(target=watch, daemon=True)
    thread.start()
    return thread


def start_live_updates(window) -> None:
    """Send each quiet-period batch of watched doc changes to the window as one update."""
    from core.docs import live

    def flush(paths):
        try:
            window.evaluate_js("window.liveUpdate&&liveUpdate(%s)" % json.dumps(paths))
        except Exception:  # noqa: BLE001 - a closed or reloading window just misses this batch
            pass

    live.add_change_listener(live.ChangeBatcher(flush).add)


def full_refresh() -> dict:
    """Reload the catalog, start a search reindex, then swap a freshly built page into the window."""
    import webview
    import shell_build
    from core.docs import catalog
    from core.service import reindex_job
    if not webview.windows:
        return {"ok": False, "error": "no window"}
    try:
        html = shell_build.build_html()
    except Exception as exc:  # noqa: BLE001 - a failed build keeps the current page and reports why
        return {"ok": False, "error": str(exc)[:200]}
    # The page arrives under a splash that is already showing, so it starts shown instead of fading in again.
    html = html.replace('class="app-splash"', 'class="app-splash is-held"', 1)
    catalog.rebuild_index()
    reindex_job.start()
    # Load after this call returns, so the bridge answers before the page is replaced.
    threading.Timer(0.1, webview.windows[0].load_html, args=(html,)).start()
    return {"ok": True, "error": ""}


def toggle_fullscreen() -> bool:
    """Flip the first window between fullscreen and normal; False when there is no window."""
    import webview
    if not webview.windows:
        return False
    webview.windows[0].toggle_fullscreen()
    return True


def pick_save_path(filename: str) -> str:
    """Show a save dialog for an .html file; the chosen path, or an empty string when cancelled."""
    import webview
    if not webview.windows:
        return ""
    chosen = webview.windows[0].create_file_dialog(
        webview.SAVE_DIALOG, save_filename=filename, file_types=("HTML file (*.html)",))
    if not chosen:
        return ""
    return str(chosen if isinstance(chosen, str) else chosen[0])
