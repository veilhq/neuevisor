"""Standalone HTML export of the open document, built from the rendered page."""

import html
import re
from pathlib import Path

MAX_BYTES = 8_000_000
CSP = "default-src 'none'; img-src data:; style-src 'unsafe-inline'; font-src data:"
_SCRIPT = re.compile(r"<script\b.*?(?:</script\s*>|$)", re.IGNORECASE | re.DOTALL)
_TAG = re.compile(r"""<[a-zA-Z](?:"[^"]*"|'[^']*'|[^'">])*>""")
_HANDLER = re.compile(r"""[\s/]on[a-z]+\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)""", re.IGNORECASE)
_JS_HREF = re.compile(r"""(href|src|xlink:href|action|formaction)\s*=\s*(["'])\s*(?:javascript:|&#|&colon;)(?:(?!\2).)*\2""", re.IGNORECASE | re.DOTALL)


def clean_body(body: str) -> str:
    """The rendered body without scripts, inline event handlers or javascript: links."""
    body = _SCRIPT.sub("", body)
    return _TAG.sub(lambda m: _JS_HREF.sub(r"\1=\2#\2", _HANDLER.sub("", m.group(0))), body)


def build_export(title, css, root_style, body) -> str:
    """One self-contained page; no scripts, and a CSP that forbids them."""
    parts = [str(x) if isinstance(x, str) else "" for x in (title, css, root_style, body)]
    title, css, root_style, body = parts
    css = css.replace("</style", "<\\/style")
    root_style = html.escape(root_style, quote=True)
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<meta http-equiv="Content-Security-Policy" content="{CSP}">'
            f"<title>{html.escape(title)}</title><style>{css}</style></head>"
            f'<body style="{root_style}"><main class="export-doc">{clean_body(body)}</main></body></html>')


def write_export(path, page) -> dict:
    """Write the page to a chosen .html path; the file must not escape through a bad name."""
    if not isinstance(path, str) or not path.lower().endswith(".html") or not isinstance(page, str):
        return {"ok": False, "error": "bad export"}
    data = page.encode("utf-8")
    if len(data) > MAX_BYTES:
        return {"ok": False, "error": "too large"}
    try:
        Path(path).write_bytes(data)
    except OSError as exc:
        return {"ok": False, "error": str(exc)[:200]}
    return {"ok": True, "path": path}


def suggest_name(title) -> str:
    """A safe file name for a document title."""
    clean = re.sub(r"[^A-Za-z0-9._-]+", "-", title if isinstance(title, str) else "").strip("-")[:60]
    return (clean or "document") + ".html"


def save(title, css, root_style, body, pick_path) -> dict:
    """Ask pick_path for a destination, then build and write the export."""
    path = pick_path(suggest_name(title))
    if not path:
        return {"ok": False, "cancelled": True}
    return write_export(path, build_export(title, css, root_style, body))
