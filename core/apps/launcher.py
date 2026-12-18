"""The launcher layer: hyper apps from the HyperKit registry with their marks, and launching one."""

import re
import subprocess
import sys

import config

NEUEVISOR_ID = "neuevisor"
LAUNCH_DEV_ID = "launchdev"
SKIPPED_IDS = frozenset({"hypervisor"})
_marks: dict[str, tuple[str, str]] = {}


def _kit():
    """The HyperKit registry and run-state modules, imported on first use."""
    if str(config.HYPERKIT_PYTHON_DIR) not in sys.path:
        sys.path.append(str(config.HYPERKIT_PYTHON_DIR))
    import app_registry
    import run_state
    return app_registry, run_state


def load_mark(path) -> tuple[str, str]:
    """The (viewBox, inner markup) of an SVG mark file; empty strings when it is missing."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return "", ""
    box = re.search(r'viewBox="([^"]+)"', text)
    inner = re.search(r"<svg[^>]*>(.*)</svg>", text, re.DOTALL)
    markup = re.sub(r">\s+<", "><", inner.group(1).strip()) if inner else ""
    return (box.group(1) if box else ""), markup


def _mark(app_id: str) -> tuple[str, str]:
    if app_id not in _marks:
        path = config.APP_MARKS.get(app_id)
        _marks[app_id] = load_mark(path) if path else ("", "")
    return _marks[app_id]


def list_apps() -> list[dict]:
    """Neuevisor (active) first, then every registry app that has a mark, then LaunchDev."""
    registry, _ = _kit()
    entries = [(NEUEVISOR_ID, "Neuevisor", True)]
    entries += [(e.id, e.label, False) for e in registry.apps() if e.id not in SKIPPED_IDS | {NEUEVISOR_ID}]
    entries.append((LAUNCH_DEV_ID, "LaunchDev", False))
    out = []
    for app_id, label, active in entries:
        box, inner = _mark(app_id)
        if inner:
            out.append({"id": app_id, "label": label, "viewBox": box, "inner": inner, "active": active})
    return out


def run_state():
    """HyperKit's run-state module: launch, pid_alive and terminate_pid."""
    return _kit()[1]


def _launch_backend():
    return run_state().launch


def _open_console(script) -> None:
    subprocess.Popen(["cmd", "/c", str(script)], cwd=str(script.parent),
                     creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))


def launch_dev() -> dict:
    """Open the dev environment launcher script in a new console."""
    script = config.LAUNCH_DEV_SCRIPT
    if not script.is_file():
        return {"ok": False, "focused": False, "error": f"{script.name} not found"}
    try:
        _open_console(script)
    except OSError as exc:
        return {"ok": False, "focused": False, "error": str(exc)[:200]}
    return {"ok": True, "focused": False, "error": ""}


def launch(app_id) -> dict:
    """Start another app, or focus its window; only registry ids and LaunchDev are accepted."""
    if app_id == LAUNCH_DEV_ID:
        return launch_dev()
    registry, _ = _kit()
    if not isinstance(app_id, str) or app_id == NEUEVISOR_ID or app_id in SKIPPED_IDS:
        return {"ok": False, "error": "not launchable"}
    try:
        registry.get_app(app_id)
    except KeyError:
        return {"ok": False, "error": "unknown app"}
    try:
        result = _launch_backend()(app_id)
    except Exception as exc:  # noqa: BLE001 - launching touches the OS; report instead of raising
        return {"ok": False, "error": str(exc)[:200]}
    return {"ok": bool(result.get("ok")), "focused": bool(result.get("focused")), "error": result.get("error", "")}
