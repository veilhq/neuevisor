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
- Keys: `z` browse, `m` outline, `w` width, `+` `-` `0` zoom, `Esc` close the top overlay, or with none open go home to the empty reader (also `Ctrl+F4` and the brand mark top left)
  the document. All bindings live in one registry in `assets/js/40-actions.js`.
- Command bar (`Ctrl+K`, `/` search, `>` actions): jump by work ID or filename, hybrid
  search (catalog and keyword together, a semantic group when the service is in semantic
  mode, catalog only when offline), reference-sheet commands that copy on Enter. Results
  open at the matched section.
- Directory pages (`g`): drill down, `Backspace` goes up, the "more" line opens browse
  filtered by folder. Launcher (`a`) and the empty-reader tile row start other hyper apps
  through the app registry. `?` shows every binding, generated from the registry.
- `f` / `F11` fullscreen, `r` reindex with a readout, `x` export the open document to a
  standalone HTML file (scripts and handlers stripped, no-script policy).
- Editing: `e` opens the open document as source in an editor; `Ctrl+S` saves and stays, `Tab`
  indents, `Esc` leaves (asking first when there are unsaved changes). A save re-hashes the file
  and offers reload or overwrite when it changed on disk; writes go through a temp file and an
  atomic replace. Clicking a task checkbox and changing a status are line edits through the same
  save. Tags are written by the shared metadata updater: it checks the file hash first but is
  not an atomic replace. A file that is not valid UTF-8 is refused for editing.
- Create and organize: the command bar offers New work item, New idea and New research doc
  (title prompt, built from the template), Set status, Tags, Move to done and Delete (confirmed,
  the file is removed). The same actions sit in a right-click menu on directory rows and the open
  document, and as hover icons on directory rows.
- Scratch: the backtick key opens today's journal in `.scratch/`, creating it if needed, with a
  time-stamped entry started. Scratch notes are indexed and searchable.
- Import: dropping `.md` files on the window asks for a destination folder (default `.external`)
  and opens the result; other file types are refused. Existing files are never replaced.
- Writes stay inside the document root, only to `.md` files, and every path goes through the
  same resolver as reads.
- Clipboard goes through the bridge (`copy_text`), not the page, because the page has an
  opaque origin.
- Mermaid is vendored in `assets/vendor/` and loaded on demand with `securityLevel: 'strict'`.
- A meta Content-Security-Policy allows only the hashed inline scripts and a blob script
  for Mermaid; there are no network resources at runtime.
