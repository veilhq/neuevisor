"""Import a dropped markdown file into a folder inside the workspace."""

import re
from pathlib import PurePosixPath

import config
from core.docs import write
from core.docs.safe_path import PathRejected, resolve_doc
from core.docs.sync import sync

UNSAFE = re.compile(r"[^A-Za-z0-9._ -]+")


def safe_name(name: str) -> str:
    """A plain file name with a .md suffix, stripped of folders and unusual characters."""
    base = PurePosixPath(str(name).replace("\\", "/")).name
    stem = UNSAFE.sub("-", base[:-3] if base.lower().endswith(".md") else base).strip(" .-")
    return f"{stem[:80] or 'imported'}.md"


def import_markdown(name: str, text: str, folder: str | None = None) -> dict:
    """Write a dropped .md document into folder (default the external folder) without replacing a file."""
    if not isinstance(name, str) or not name.lower().endswith(".md"):
        return {"error": "only markdown (.md) files can be imported"}
    if not isinstance(text, str) or len(text.encode("utf-8")) > config.MAX_IMPORT_BYTES:
        return {"error": "that file is too large to import"}
    if folder is not None and not isinstance(folder, str):
        return {"error": "invalid folder"}
    target = (folder or config.IMPORT_FOLDER).strip().strip("/")
    stem = safe_name(name)[:-3]
    for n in range(1, 100):
        leaf = f"{stem}.md" if n == 1 else f"{stem}-{n}.md"
        try:
            rel, full = resolve_doc(f"{target}/{leaf}")
        except PathRejected as exc:
            return {"error": str(exc)}
        if not full.exists():
            break
    else:
        return {"error": "too many files with that name"}
    result = write.save(rel, text, None)
    if result.get("ok"):
        sync([rel])
    return result
