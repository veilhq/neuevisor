"""Run every check: static rules, design lint, shell build, tests. --ui adds the window smoke run. Exit 1 on any failure."""
import ast
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

APP = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(APP))
import config  # noqa: E402
import shell_build  # noqa: E402

MAX_MODULE_LINES = 400
SOFT_FUNCTION_LINES = 50
FORBIDDEN_IN_CORE = {"bridge", "views", "webview", "neuevisor"}
FORBIDDEN_IN_VIEWS = {"bridge", "webview", "neuevisor"}
SKIP_DIRS = {".git", "__pycache__", "venv", ".venv"}
VENDOR_PREFIX = "assets/vendor/"
BINARY_EXT = {".png", ".jpg", ".jpeg", ".gif", ".ico", ".woff", ".woff2", ".ttf", ".db", ".pyc", ".lnk"}
ENGINE_HOSTS = ("core/index/", "core/service/", "tools/", "tests/")
LONG_FUNCTIONS_FILE = APP / "tools" / "long_functions.json"
HYGIENE_SKIP = ("tests/golden/", "tests/data/")
HYGIENE_PATTERNS = [(re.compile(r"WI-\d+"), "work item ID"), (re.compile(r"\.hyper" + "space"), "workspace path")]

failures: list[str] = []


def files(suffixes=None):
    for dirpath, dirnames, names in os.walk(APP):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in names:
            path = Path(dirpath) / name
            if suffixes is None or path.suffix in suffixes:
                yield path


def rel(path: Path) -> str:
    return path.relative_to(APP).as_posix()


def fail(message: str) -> None:
    failures.append(message)
    print("  FAIL", message)


def run_tests() -> tuple[int, int]:
    """Run each test module in its own process; return (tests run, modules failed)."""
    total = bad = 0
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    for path in sorted((APP / "tests").glob("test_*.py")):
        start = time.time()
        proc = subprocess.run([sys.executable, "-B", "-m", f"tests.{path.stem}"], cwd=APP, env=env,
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        out = proc.stdout + proc.stderr
        m = re.search(r"Ran (\d+) tests?", out)
        ran = int(m.group(1)) if m else 0
        total += ran
        status = "ok" if proc.returncode == 0 and ran else "FAILED"
        print(f"  {path.stem}: {ran} tests, {status} ({time.time() - start:.1f}s)")
        for line in out.splitlines():
            if line.startswith("timings:"):
                print("    " + line)
        if status != "ok":
            bad += 1
            fail(f"{path.stem} failed")
            print(out[-3000:])
    return total, bad


def imported_roots(tree: ast.AST):
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield node.lineno, alias.name.split(".")[0]
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            yield node.lineno, node.module.split(".")[0]


def check_import_direction() -> None:
    """Core imports no bridge, views, webview or app module; views may import core but not bridge or webview."""
    layers = (("core/", FORBIDDEN_IN_CORE, "core"), ("views/", FORBIDDEN_IN_VIEWS, "views"))
    for path in files({".py"}):
        for prefix, forbidden, label in layers:
            if not rel(path).startswith(prefix):
                continue
            for line, root in imported_roots(ast.parse(path.read_text(encoding="utf-8"))):
                if root in forbidden:
                    fail(f"{rel(path)}:{line} {label} imports {root}")


def check_index_owner() -> None:
    """Only the index package, the service and tools build the engine; everything else uses core.index.access."""
    for path in files({".py"}):
        name = rel(path)
        if name.startswith(ENGINE_HOSTS) or name in ("build.py", "config.py"):
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            mods = [node.module] if isinstance(node, ast.ImportFrom) and node.module else []
            mods += [a.name for a in node.names] if isinstance(node, ast.Import) else []
            if any(m == "core.index.engine" for m in mods):
                fail(f"{name}:{node.lineno} imports the index engine outside the index owner")


def check_ascii() -> None:
    for path in files():
        if path.suffix in BINARY_EXT or rel(path).startswith(VENDOR_PREFIX):
            continue
        data = path.read_bytes()
        try:
            data.decode("ascii")
        except UnicodeDecodeError as exc:
            line = data[:exc.start].count(b"\n") + 1
            fail(f"{rel(path)}:{line} non-ASCII character")


def check_hygiene() -> None:
    for path in files():
        name = rel(path)
        if name.startswith(VENDOR_PREFIX) or name == "generated_html.py":
            continue
        if path.suffix == ".md" and name != "README.md":
            fail(f"{name}: only README.md may be a markdown file")
        if path.suffix not in {".py", ".md", ".lock", "", ".js", ".css", ".html"} or name.startswith(HYGIENE_SKIP):
            continue
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for pattern, label in HYGIENE_PATTERNS:
                if pattern.search(line):
                    fail(f"{name}:{lineno} contains a {label}")


def check_sizes() -> list[str]:
    long_functions = []
    for path in files({".py"}):
        text = path.read_text(encoding="utf-8")
        if len(text.splitlines()) > MAX_MODULE_LINES:
            fail(f"{rel(path)} has {len(text.splitlines())} lines (max {MAX_MODULE_LINES})")
        for node in ast.walk(ast.parse(text)):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                length = node.end_lineno - node.lineno + 1
                if length > SOFT_FUNCTION_LINES:
                    long_functions.append(f"{rel(path)}:{node.name} {length}")
    return long_functions


def check_long_function_ratchet(long_functions: list[str]) -> None:
    """Long functions may not grow or multiply beyond the recorded allowlist."""
    allowed = json.loads(LONG_FUNCTIONS_FILE.read_text(encoding="ascii"))
    for entry in long_functions:
        key, length = entry.rsplit(" ", 1)
        if key not in allowed:
            fail(f"{key} is {length} lines and not in the long function allowlist")
        elif int(length) > allowed[key]:
            fail(f"{key} grew from {allowed[key]} to {length} lines")


def check_undefined_names() -> None:
    proc = subprocess.run([sys.executable, "-B", "-m", "pyflakes", "."], cwd=APP,
                          capture_output=True, text=True)
    for line in proc.stdout.splitlines():
        if "undefined name" in line:
            fail(line.strip())


def check_design_lint() -> None:
    """HyperKit design lint over the app's stylesheets; shared HyperKit findings are reported, not failed."""
    sys.path.insert(0, str(config.HYPERKIT_PYTHON_DIR))
    import design_lint
    found = design_lint.lint_paths(design_lint.app_sources(APP))
    shared = design_lint.lint_paths(design_lint.shared_sources())
    print(f"  design-lint: {len(found)} off-scale values in the app, {len(shared)} in shared HyperKit")
    for v in found:
        fail(f"{rel(v.path)}:{v.line} {v.selector} {v.prop}: {v.value} ({v.category})")


def build_shell() -> None:
    try:
        size = shell_build.build()
    except (OSError, ValueError) as exc:
        fail(f"shell build: {exc}")
        return
    print(f"  shell built: {size} bytes -> generated_html.py")


def run_ui_smoke() -> int:
    proc = subprocess.run([sys.executable, "-B", str(APP / "tools" / "ui_smoke.py")], cwd=APP, text=True,
                          encoding="utf-8", errors="replace", capture_output=True)
    print(proc.stdout + proc.stderr, end="")
    return proc.returncode


def write_long_function_allowlist() -> None:
    """Rewrite the allowlist from the current code (run only when a carry-over is accepted or shrinks)."""
    entries = dict(e.rsplit(" ", 1) for e in check_sizes())
    data = {k: int(v) for k, v in sorted(entries.items())}
    LONG_FUNCTIONS_FILE.write_text(json.dumps(data, indent=1) + "\n", encoding="ascii")


def main() -> int:
    if "--update-long-functions" in sys.argv:
        write_long_function_allowlist()
        return 0
    print("static checks")
    check_import_direction()
    check_index_owner()
    check_ascii()
    check_hygiene()
    check_undefined_names()
    long_functions = check_sizes()
    check_long_function_ratchet(long_functions)
    print(f"  functions over {SOFT_FUNCTION_LINES} lines (ratcheted allowlist): {len(long_functions)}")
    print("shell")
    check_design_lint()
    build_shell()
    print("tests")
    total, bad_modules = run_tests()
    if "--ui" in sys.argv:
        print("ui smoke")
        if run_ui_smoke():
            fail("ui smoke failed")
    print(f"{total} tests, {bad_modules} failed modules, {len(failures)} failures")
    if failures:
        print("BUILD FAILED")
        return 1
    print("BUILD OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
