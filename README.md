# Neuevisor

A desktop app for reading, searching and maintaining a folder of markdown documents.
It keeps the document conventions (templates, statuses, required sections, tags) in data
files rather than in code, validates documents against them, and searches them by keyword
and by meaning through a local index.

## Layout

- `neuevisor.py` - entry point
- `config.py` - every path, port and state location
- `core/` - document model, conventions, validation, rendering, index and work item logic,
  one package per subsystem; it never imports the bridge, views or the window toolkit
- `bridge/` - the single seam the interface calls
- `views/` - one folder per view
- `assets/` - shell markup, stylesheets and scripts
- `tests/` - mirrors `core/`
- `build.py` - runs the tests, the import-direction check and the ASCII check

## Data and settings

The app folder is read-only at run time. Index, logs, registry and state live in a per-user
data folder (`%LOCALAPPDATA%\Neuevisor` by default). The document root, design system path and
index service port are set in `config.py` and can be overridden with environment variables:
`NEUEVISOR_WORKSPACE_ROOT`, `NEUEVISOR_DATA_DIR`, `NEUEVISOR_HYPERKIT_DIR`,
`NEUEVISOR_TEMPLATES_DIR`, `NEUEVISOR_INDEX_PORT`.

## Index service

`python -m core.service` starts a small HTTP service on 127.0.0.1 (port 8738 by default). It is the
only process that loads the embedding and rerank models and the only writer of the index database.
It answers keyword and exact-ID searches from a read-only connection while the models load, and
semantic searches once they are ready. Every request must carry its own Host, and any Origin header
must be its own; otherwise it is refused with 403. Endpoints: `GET /health`, `POST /search`,
`POST /keyword`, `POST /related`, `POST /reindex` (JSON bodies). `tools/benchmark.py` times a semantic search
in-process against the same search over the service.

## Environment

Python 3.11. The pinned environment lives in the per-user data folder:

    python -m venv %LOCALAPPDATA%\Neuevisor\venv
    %LOCALAPPDATA%\Neuevisor\venv\Scripts\python -m pip install -r requirements.lock

## Build

    %LOCALAPPDATA%\Neuevisor\venv\Scripts\python build.py

Any failing test, import-direction violation or non-ASCII character stops the build with a
non-zero exit code.
`build.py` also runs the design lint over `assets/` and rebuilds the shell
(`generated_html.py`, gitignored). `python build.py --ui` additionally runs
`tools/ui_smoke.py`, which opens a real PyWebView window on a fixture tree and checks the
shell through `evaluate_js`.

## Shell

`neuevisor.py` opens one window on the generated shell (`assets/shell.html` plus numbered
`assets/css/*.css` and `assets/js/*.js`). It starts the index service on port 8738 when
`/health` does not answer, watches the catalog, and follows the Hypervisor theme by
reading its `preferences.json` (never writing it). The bridge in `bridge/` is thin and
validates every path.

- Browse overlay (`z`): filter chips for type, project, status, tag, recency, folder and
  scope; Recent and Latest are capped at 12 with a "more" line; arrows and Enter drive it.
- Reader: title, chip strip, drift and freshness readout, body, Backlinks and Related.
- Keys: `z` browse, `m` outline, `w` width, `+` `-` `0` zoom, `Esc` close, `Ctrl+F4` close
  the document. All bindings live in one registry in `assets/js/40-actions.js`.
- Mermaid is vendored in `assets/vendor/` and loaded on demand with `securityLevel: 'strict'`.
- A meta Content-Security-Policy allows only the hashed inline scripts and a blob script
  for Mermaid; there are no network resources at runtime.
