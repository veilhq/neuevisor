"""Control of the shared MCP HTTP service: status, start, stop and restart.

The service outlives this app on purpose, so it is only ever started or stopped on an explicit request.
A lock file beside the server script holds the running PID.
"""

import socket
import subprocess
import sys
import time

import config
from core.apps import launcher
from core.log import get_logger

logger = get_logger("mcp")
DETACHED = 0x00000008 | 0x00000200 | 0x08000000  # detached, new process group, no console window
FREE_POLLS = 20
READY_POLLS = 20
POLL_SECONDS = 0.25
_proc: subprocess.Popen | None = None


def _pid_alive(pid: int) -> bool:
    return bool(launcher.run_state().pid_alive(pid))


def _terminate_pid(pid: int) -> bool:
    return bool(launcher.run_state().terminate_pid(pid))


def port_open(timeout: float = 0.3) -> bool:
    """True when something accepts connections on the service port."""
    try:
        with socket.create_connection((config.MCP_HOST, config.MCP_PORT), timeout=timeout):
            return True
    except OSError:
        return False


def read_lock() -> int | None:
    """The PID in the lock file when it names a live process; a stale or unreadable lock is removed."""
    lock = config.MCP_LOCK_FILE
    if not lock.exists():
        return None
    try:
        pid = int(lock.read_text(encoding="utf-8").strip().split("\n")[0])
    except (ValueError, OSError, IndexError):
        lock.unlink(missing_ok=True)
        return None
    if _pid_alive(pid):
        return pid
    lock.unlink(missing_ok=True)
    return None


def status() -> dict:
    """Current service state for the settings view."""
    pid = read_lock()
    return {"ok": True, "running": pid is not None, "pid": pid, "port": config.MCP_PORT,
            "port_open": port_open(), "owned": _proc is not None and pid == _proc.pid,
            "available": config.MCP_SERVER_SCRIPT.exists()}


def _wait_port_free() -> bool:
    for _ in range(FREE_POLLS):
        if not port_open():
            return True
        time.sleep(POLL_SECONDS)
    return False


def _wait_ready(proc: subprocess.Popen) -> dict:
    """Poll up to ten seconds for the new process to accept connections."""
    global _proc
    for _ in range(READY_POLLS):
        time.sleep(POLL_SECONDS * 2)
        if proc.poll() is not None:
            _proc = None
            return {"ok": False, "error": f"service exited during startup (code {proc.returncode})"}
        if port_open():
            return {"ok": True, "pid": proc.pid, "action": "launched"}
    return {"ok": True, "pid": proc.pid, "action": "launched", "warning": "not ready within 10s"}


def _replace(existing: int) -> dict | None:
    """Terminate a running instance and wait for its port; an error dict when it will not free."""
    _terminate_pid(existing)
    if not _wait_port_free():
        return {"ok": False, "error": f"port {config.MCP_PORT} still in use after terminate"}
    config.MCP_LOCK_FILE.unlink(missing_ok=True)
    return None


def start(replace: bool = False) -> dict:
    """Launch the service; with replace, bounce a running one, otherwise attach to it."""
    global _proc
    if not config.MCP_SERVER_SCRIPT.exists():
        return {"ok": False, "error": "MCP server script not found"}
    existing = read_lock()
    if existing is not None:
        if not replace:
            return {"ok": True, "pid": existing, "action": "attached"}
        failed = _replace(existing)
        if failed:
            return failed
    if port_open():
        return {"ok": False, "error": f"port {config.MCP_PORT} in use by an unknown process"}
    flags = DETACHED if sys.platform == "win32" else 0
    try:
        _proc = subprocess.Popen([sys.executable, str(config.MCP_SERVER_SCRIPT), "--http"],
                                 cwd=str(config.MCP_SERVER_SCRIPT.parent), stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
    except OSError as exc:
        return {"ok": False, "error": f"could not launch: {exc}"[:200]}
    logger.info("MCP service launched (PID %d)", _proc.pid)
    return _wait_ready(_proc)


def stop() -> dict:
    """Stop the service we launched, or the one named by the lock file."""
    global _proc
    if _proc is not None:
        pid, proc, _proc = _proc.pid, _proc, None
        try:
            proc.terminate()
            proc.wait(timeout=5)
        except (subprocess.TimeoutExpired, OSError):
            try:
                proc.kill()
            except OSError:
                pass
        config.MCP_LOCK_FILE.unlink(missing_ok=True)
        return {"ok": True, "pid": pid, "action": "stopped"}
    pid = read_lock()
    if pid is None:
        return {"ok": True, "action": "not running"}
    done = _terminate_pid(pid)
    config.MCP_LOCK_FILE.unlink(missing_ok=True)
    if not done:
        return {"ok": False, "error": f"could not terminate PID {pid}"}
    return {"ok": True, "pid": pid, "action": "stopped"}


def restart() -> dict:
    """Stop any running instance and launch a fresh one."""
    return start(replace=True)
