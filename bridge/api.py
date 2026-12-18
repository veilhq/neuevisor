"""The JS bridge: path-checked reads for the shell. It holds no logic of its own."""

import webbrowser

from bridge import runtime
from core.apps import launcher, mcp
from core.crud.compose import create_from_title
from core.docs import directory, import_doc, organize, scratch, sections, write, writeback
from core.docs.safe_path import PathRejected, resolve_doc
from core.render import reader
from core.search import hybrid
from core.service import client, reindex_job
from core.ui import clipboard, export, palette, screensaver, state, theme
from views import logs, range as range_view, roadmap, settings

URL_SCHEMES = ("http://", "https://")


def _checked(call, *args):
    """Run a path-checked core call; a rejected path comes back as an error entry."""
    try:
        return call(*args)
    except PathRejected as exc:
        return {"error": str(exc)}


class NeuevisorAPI:
    """Methods the shell calls through pywebview. Every path argument is checked against the workspace root."""

    def list_docs(self) -> list:
        return reader.list_documents()

    def open_doc(self, path) -> dict:
        try:
            doc = reader.open_document(path)
        except PathRejected as exc:
            return {"error": str(exc), "path": path if isinstance(path, str) else ""}
        if "error" not in doc:
            doc["related"] = reader.related_documents(doc["path"])
            doc["hash"] = write.disk_hash(resolve_doc(doc["path"])[1])
        return doc

    def reindex_status(self) -> dict:
        try:
            info = client.health(timeout=3.0)
        except (OSError, ValueError, client.ServiceError):
            return {"state": "offline", "semantic": False, "indexing": False, "chunks": 0, "last_reindex": None}
        return {k: info.get(k) for k in ("state", "semantic", "indexing", "chunks", "last_reindex")}

    def get_accent(self) -> dict:
        return palette.read_palette()

    def mermaid_source(self) -> str:
        return state.read_mermaid()

    def open_external(self, url) -> bool:
        if not isinstance(url, str) or not url.lower().startswith(URL_SCHEMES) or len(url) > 2000:
            return False
        return bool(webbrowser.open(url))

    def get_ui_state(self) -> dict:
        return state.load()

    def set_ui_state(self, values) -> bool:
        return state.save(values)

    def search_local(self, query) -> dict:
        return hybrid.local_results(query)

    def search_keyword(self, query) -> dict:
        return hybrid.keyword_hits(query)

    def search_semantic(self, query) -> dict:
        return hybrid.semantic_hits(query)

    def list_directory(self, path="") -> dict:
        return directory.list_directory(path)

    def list_apps(self) -> list:
        return launcher.list_apps()

    def launch_app(self, app_id) -> dict:
        return launcher.launch(app_id)

    def start_reindex(self) -> dict:
        return reindex_job.start()

    def reindex_progress(self) -> dict:
        return reindex_job.status()

    def full_refresh(self) -> dict:
        return runtime.full_refresh()

    def toggle_fullscreen(self) -> bool:
        return runtime.toggle_fullscreen()

    def copy_text(self, text) -> bool:
        return clipboard.copy_text(text)

    def copy_section(self, path, title, occurrence=0) -> dict:
        found = _checked(sections.section_markdown, path, title, occurrence)
        if "error" in found:
            return found
        return {"ok": clipboard.copy_text(found["text"]), "chars": len(found["text"])}

    def export_doc(self, title, css, root_style, body) -> dict:
        return export.save(title, css, root_style, body, runtime.pick_save_path)

    def read_for_edit(self, path) -> dict:
        return _checked(write.read_for_edit, path)

    def save_doc(self, path, text, base_hash, force=False) -> dict:
        return _checked(writeback.save_doc, path, text, base_hash, bool(force))

    def toggle_task(self, path, line, checked, base_hash) -> dict:
        return _checked(writeback.toggle_task, path, line, bool(checked), base_hash)

    def set_status(self, path, status, base_hash) -> dict:
        return _checked(writeback.set_status, path, status, base_hash)

    def create_doc(self, kind, title) -> dict:
        return create_from_title(kind, title)

    def set_tags(self, path, tags, base_hash=None) -> dict:
        if base_hash is not None and not isinstance(base_hash, str):
            return {"error": "invalid hash"}
        return _checked(organize.set_tags, path, tags, base_hash)

    def move_done(self, path) -> dict:
        return _checked(organize.move_done, path)

    def delete_doc(self, path) -> dict:
        return _checked(organize.delete_doc, path)

    def doc_options(self, path) -> dict:
        return _checked(organize.doc_options, path)

    def list_folders(self) -> list:
        return organize.folders()

    def open_scratch(self) -> dict:
        return scratch.open_today()

    def import_doc(self, name, text, folder=None) -> dict:
        return import_doc.import_markdown(name, text, folder)

    def views_available(self) -> dict:
        return settings.available()

    def roadmap_data(self) -> dict:
        return roadmap.build()

    def roadmap_progress(self) -> dict:
        return roadmap.refresh()

    def range_status(self) -> dict:
        return range_view.status()

    def range_connect(self, token, env) -> dict:
        return range_view.connect(token, env)

    def range_disconnect(self) -> dict:
        return range_view.clear()

    def range_refresh(self) -> dict:
        return range_view.refresh()

    def logs_list(self) -> dict:
        return logs.list_logs()

    def logs_tail(self, source, name, offset=None) -> dict:
        return logs.tail_log(source, name, offset)

    def theme_state(self) -> dict:
        return theme.state()

    def theme_set(self, values) -> dict:
        return theme.update(values)

    def theme_new_map(self, name) -> dict:
        return theme.new_map(name)

    def theme_save_map(self, key, entry) -> dict:
        return theme.save_map(key, entry)

    def theme_delete_map(self, key) -> dict:
        return theme.delete_map(key)

    def mcp_status(self) -> dict:
        return mcp.status()

    def mcp_start(self) -> dict:
        return mcp.start()

    def mcp_stop(self) -> dict:
        return mcp.stop()

    def mcp_restart(self) -> dict:
        return mcp.restart()

    def screensaver_get(self) -> dict:
        return screensaver.get()

    def screensaver_set(self, values) -> dict:
        return screensaver.save(values)
