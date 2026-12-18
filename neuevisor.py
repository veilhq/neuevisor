"""Neuevisor: one window over the workspace docs, with the catalog watcher and the index service."""

import json
import sys
import time

import config
import shell_build
from bridge.api import NeuevisorAPI
from bridge.runtime import ensure_index_service, start_live_updates, start_theme_watcher
from core.docs import catalog, snapshot
from core.ui import palette

TITLE = "Neuevisor"
BACKGROUND = "#030305"


def load_shell() -> tuple[str, str | None]:
    """Assemble the shell in memory; on failure open the last built copy and return a notice for the window."""
    try:
        return shell_build.build_html(), None
    except Exception as exc:  # noqa: BLE001 - any build failure should still open the last good shell
        if not config.GENERATED_SHELL_FILE.exists():
            raise
        from generated_html import HTML
        return HTML, f"Neuevisor build failed, showing the last good build: {exc}"


def set_app_user_model_id() -> None:
    """Give the process its own taskbar identity so the shortcut and the window group together."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(config.APP_USER_MODEL_ID)
    except (AttributeError, OSError):
        pass


def main() -> int:
    import webview
    set_app_user_model_id()
    html, notice = load_shell()
    palette.migrate()
    # A saved catalog opens the window at once; the full read from disk follows in the background.
    from_snapshot = snapshot.load()
    if not from_snapshot:
        catalog.rebuild_index()
        snapshot.save()
    catalog.start_watcher()
    ensure_index_service()
    window = webview.create_window(TITLE, html=html, js_api=NeuevisorAPI(), width=1280, height=860,
                                   min_size=(720, 480), background_color=BACKGROUND)

    def on_start():
        time.sleep(1)
        try:
            sys.path.append(str(config.HYPERKIT_PYTHON_DIR))
            from window_chrome import apply_window_chrome
            apply_window_chrome(TITLE, config.ICON_FILE)
        except Exception:  # noqa: BLE001 - chrome is cosmetic
            pass
        if notice:
            window.evaluate_js("window.HvToast&&window.HvToast.show({variant:'error',message:%s,duration:'sticky'})" % json.dumps(notice))
        start_theme_watcher(window)
        start_live_updates(window)
        if from_snapshot:
            snapshot.refresh_in_background()

    icon = str(config.ICON_FILE) if config.ICON_FILE.exists() else None
    webview.start(on_start, icon=icon, debug=False)
    snapshot.save()
    return 0


if __name__ == "__main__":
    sys.exit(main())
