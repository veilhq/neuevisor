"""Shared state and the page driver for the UI smoke run."""
import json
import threading
import time

SMOKE_PATH = "work/to-do/smoke-diagram.md"
LINKER_PATH = "work/to-do/smoke-linker.md"


results: list[tuple[str, bool, str]] = []
finished = threading.Event()


def record(name: str, ok: bool, detail: str = "") -> None:
    results.append((name, bool(ok), detail))
    print(f"  {'ok  ' if ok else 'FAIL'} {name}{' - ' + detail if detail and not ok else ''}", flush=True)


class Page:
    """Small synchronous wrapper over window.evaluate_js."""

    def __init__(self, window):
        self.window = window

    def js(self, expr: str):
        return self.window.evaluate_js(expr)

    def wait(self, expr: str, timeout: float = 15.0) -> bool:
        end = time.time() + timeout
        while time.time() < end:
            try:
                if self.js(expr):
                    return True
            except Exception:  # noqa: BLE001 - the page may still be loading
                pass
            time.sleep(0.2)
        return False

    def key(self, key: str, ctrl: bool = False) -> None:
        self.js("document.dispatchEvent(new KeyboardEvent('keydown',{key:%s,ctrlKey:%s,bubbles:true}));" % (json.dumps(key), json.dumps(ctrl)))
        time.sleep(0.25)
