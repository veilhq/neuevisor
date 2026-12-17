"""Shared filters for walking the document tree."""

# Directory names skipped when collecting documents.
SKIP_DIRS = {
    "__pycache__", "site", "learn", ".scratch", ".kb",
    ".hyperagent", ".hyperkit", ".hypereye", ".hypercycle",
    ".hyperfield", ".hyperline", ".hypernote", ".hyperbridge", ".events",
}
SKIP_FILES = {".gitkeep"}

# Non-markdown file types recognized only under the external drop folder.
EXTERNAL_EXTS = {".txt", ".log", ".sql", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".xlsx", ".docx", ".zip"}
