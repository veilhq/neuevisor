# Neuevisor

A desktop app for reading, searching and maintaining a folder of markdown documents.
It keeps the document conventions (templates, statuses, required sections, tags) in data
files rather than in code, validates documents against them, and searches them by keyword
and by meaning through a local index.

## Quick start

1. Install Python 3.11, 3.12, 3.13 or 3.14 (for example `winget install Python.Python.3.14`).
2. Put this folder and HyperKit side by side inside the documents folder Neuevisor should read:

        <docs folder>\
          .neuevisor\    this repo
          .hyperkit\     HyperKit

   The documents folder is this folder's parent; override it with `NEUEVISOR_WORKSPACE_ROOT`,
   and HyperKit's location with `NEUEVISOR_HYPERKIT_DIR`.
3. From this folder run:

        powershell -ExecutionPolicy Bypass -File create-shortcut.ps1

   The first run creates the venv at `%LOCALAPPDATA%\Neuevisor\venv` from `requirements.lock`
   using the newest supported Python it finds, then writes `Neuevisor.lnk` here.
4. Open `Neuevisor.lnk` (pin it to the taskbar if you like). The first start downloads the
   search models once; keyword search works while they load. The documents folder needs no
   setup: an empty folder opens, and the built-in document templates apply until you add your own.

If the shortcut opens no window, run the app from a console to see the error:

    %LOCALAPPDATA%\Neuevisor\venv\Scripts\python.exe neuevisor.py

To rebuild the environment, delete `%LOCALAPPDATA%\Neuevisor\venv` and rerun step 3.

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

Document conventions come from the templates folder (`templates/` under the document root). It is
optional: any convention template it lacks falls back to the built-in copy in
`core/conventions/default_templates.json`, and a file of the same name in the folder overrides it.

## Settings view

Settings opens from the command bar or with `,` and is always available. It has four tabs on a
folder-tab rail (arrow keys move between them); reopening the view returns to the last tab.

- Theme: gradient map (Mono, Frost, Tundra, Nordic, Chase) or a custom accent with a palette mode,
  plus a light mode switch. This edits the ecosystem theme every hyper app paints with, saved in the
  HyperKit theme file (`%LOCALAPPDATA%\HyperKit\theme.json`, or `HYPERKIT_THEME_FILE`). On first
  start Neuevisor creates that file from its old `theme` block, else from Hypervisor's preferences,
  which it only reads.
- Maps: Save as map keeps the colors in force as a named map of your own. Saved maps show as color
  tiles (swatches, ramp, name and accent hex); picking one puts it in force, and while it is you can
  edit its swatches, state colors and an optional five-stop ramp, rename it, or delete it (apps on a
  deleted map move to Mono).
- Screensaver: six modes (Glyph Chase, Grid, Glyph Dither, Rorschach, GL Particles, GL Dither) as preview
  cards, a stage for the selected mode with its own settings (Grid mouse interaction, the dither pattern,
  Glyph Chase color, base and mirror), an idle time, a clock face, the full-palette switch, and Start now.
  `s` also starts it, and any key or click returns to the reader. Every choice is saved in a
  `screensaver` block.
- Service: shows whether the index service and its visor MCP endpoint are running (icon plus
  text, PID and port) and offers Start, Stop and Restart. The view itself never starts it. The port
  comes from `NEUEVISOR_INDEX_PORT`; the service writes `state/visor-service.json` with its PID, port
  and MCP URL.

## Views

Roadmap, Range and Logs open in the reader pane from the command bar. Logs is always offered and
binds `l` when that key is free. Roadmap and Range stay out of the command bar until their
settings exist. Settings live in `preferences.json` in the data folder, under a `views` block
(placeholder values shown):

```json
{
  "views": {
    "roadmap": {
      "roadmap_doc": "docs/roadmap.md",
      "story_plan_doc": "docs/story-plan.md",
      "prd_sources": [{"path": "docs/product-a-prd.md", "prefix": "Product A"}],
      "lane_keywords": {"product-a": "product a"},
      "ado": {"org": "example-org", "project": "Example", "team": "Example Team"}
    },
    "range": {
      "environments": {"dev": "https://dev.example.test", "qa": "https://qa.example.test"}
    }
  }
}
```

Paths are relative to the document root. Settings are read at start and on the `r` refresh.
Each `lane_keywords` value is a case-insensitive regex matched against the lowercased capability name.

- Roadmap renders from the docs alone. Live lane and milestone progress comes from Azure DevOps
  using the Azure CLI sign-in, or the `ADO_PAT` environment variable as a fallback. Without
  either, the view says live progress is unavailable.
- Range asks for an environment and a pasted portal access token. The token is held in memory
  only, never logged or saved, so restarting the app requires signing in again. Counts and
  charts refresh every 30 seconds while the view is open.
- Logs lists the workspace logs folder and Neuevisor's own logs (rotation backups excluded),
  tails the chosen file, filters by text, and copies a line on double-click.

## Index service

`python -m core.service` starts a small HTTP service on 127.0.0.1 (port 8738 by default). It is the
only process that loads the embedding and rerank models and the only writer of the index database.
It answers keyword and exact-ID searches from a read-only connection while the models load, and
semantic searches once they are ready. Every request must carry its own Host, and any Origin header
must be its own; otherwise it is refused with 403. Endpoints: `GET /health`, `POST /search`,
`POST /keyword`, `POST /related`, `POST /reindex` (JSON bodies). `tools/benchmark.py` times a semantic search
in-process against the same search over the service.

## Environment

Python 3.11 through 3.14; `requirements.lock` installs on each. The pinned environment lives in
the per-user data folder:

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
`/health` does not answer, watches the catalog, and follows the shared HyperKit theme
file. The bridge in `bridge/` is thin and
validates every path.

Start-up reads the catalog from `state/catalog-snapshot.json` (one file, written after each full
rebuild and on exit) so the window opens without reading every document first. The full read
from disk then runs in the background, and any document that changed since the snapshot reaches
the page as a normal live update. With no usable snapshot (first run, another workspace root, or
a damaged file) start-up reads the documents before opening the window, as before.

- Browse overlay (`z`): filter chips for type, project, status, tag, recency, folder and
  scope; Recent and Latest are capped at 12 with a "more" line; arrows and Enter drive it.
- Reader: title, chip strip, drift and freshness readout, body, Backlinks and Related.
  Each H2 section folds from its heading; hovering a heading shows a copy button that copies
  that section's markdown as saved on disk, without the heading line.
- Keys: `z` browse, `m` outline, `w` width, `+` `-` `0` zoom, `Esc` close the top overlay, or with none open go home to the empty reader (also `Ctrl+F4` and the brand mark top left)
  the document. All bindings live in one registry in `assets/js/40-actions.js`.
- Command bar (`Ctrl+K`, `/` search, `>` actions): jump by work ID or filename, hybrid
  search (catalog and keyword together, a semantic group when the service is in semantic
  mode, catalog only when offline), reference-sheet commands that copy on Enter. Results
  open at the matched section.
- Directory pages (`g`): drill down, `Backspace` goes up, the "more" line opens browse
  filtered by folder. Launcher (`a`) and the empty-reader tile row start other hyper apps
  through the app registry (Hypervisor is left out); the last tile, LaunchDev, opens the
  workspace `launch.cmd` dev environment launcher in a new console. `?` shows every binding,
  generated from the registry.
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
- Clipboard goes through the bridge (`copy_text`, `copy_section`), not the page, because the
  page has an opaque origin.
- Mermaid is vendored in `assets/vendor/` and loaded on demand with `securityLevel: 'strict'`.
- A meta Content-Security-Policy allows only the hashed inline scripts and a blob script
  for Mermaid; there are no network resources at runtime.
