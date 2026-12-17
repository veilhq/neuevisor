"""Allowlist HTML sanitizer (stdlib only) for rendered document bodies."""

import html
import re
from html.parser import HTMLParser

ALLOWED_TAGS = frozenset({
    "a", "b", "blockquote", "br", "code", "dd", "del", "details", "div", "dl", "dt", "em", "h1", "h2", "h3",
    "h4", "h5", "h6", "hr", "i", "img", "ins", "kbd", "li", "mark", "ol", "p", "pre", "s", "section", "span",
    "strong", "sub", "summary", "sup", "table", "tbody", "td", "tfoot", "th", "thead", "tr", "u", "ul",
})
VOID_TAGS = frozenset({"br", "hr", "img"})
# Elements removed together with everything inside them.
DROP_SUBTREE = frozenset({
    "script", "style", "iframe", "frame", "frameset", "object", "embed", "applet", "template", "noscript",
    "svg", "math", "form", "textarea", "select", "button", "link", "meta", "base", "title", "head", "audio",
    "video", "source", "track", "canvas", "dialog", "portal", "xmp", "plaintext",
})
ALLOWED_ATTRS = frozenset({
    "class", "id", "title", "alt", "href", "src", "rel", "align", "start", "colspan", "rowspan", "width",
    "height", "data-citation", "data-line", "data-src", "data-doc", "data-h",
})
URL_ATTRS = frozenset({"href", "src"})
SAFE_LINK = re.compile(r"^(https?|mailto):", re.IGNORECASE)
SAFE_IMAGE = re.compile(r"^data:image/(png|gif|jpeg|webp);base64,[A-Za-z0-9+/=]+$", re.IGNORECASE)
SCHEME = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.\-]*:")
CLASS_TOKEN = re.compile(r"^[A-Za-z0-9_\-]+$")
# Class names the renderer emits; anything else (shell chrome names included) is dropped.
CLASS_PREFIXES = ("doc-", "admonition", "source", "ref-card", "task", "highlight", "code-", "mermaid",
                  "citation", "collapsible", "bookmark-card", "meta-", "section-icon", "img-blocked",
                  "backlink", "related-", "sources-", "markdown-body", "language-")
CONTROL = re.compile(r"[\x00-\x20\x7f]+")


def _safe_href(value: str) -> str | None:
    cleaned = CONTROL.sub("", value)
    if cleaned.startswith("#") or SAFE_LINK.match(cleaned):
        return value.strip()
    return None if SCHEME.match(cleaned) else value.strip()


class _Sanitizer(HTMLParser):
    def __init__(self, id_prefix: str, drop_classes: frozenset):
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.stack: list[str] = []
        self.skip = 0
        self.show_raw = False
        self.id_prefix = id_prefix
        self.drop_classes = drop_classes

    def _attrs(self, tag: str, attrs) -> str | None:
        parts = []
        for name, raw in attrs:
            name = (name or "").lower()
            value = raw or ""
            if name not in ALLOWED_ATTRS or name.startswith("on"):
                continue
            if name == "class":
                tokens = [t for t in value.split() if CLASS_TOKEN.match(t) and t.startswith(CLASS_PREFIXES)]
                if set(tokens) & self.drop_classes:
                    return None
                if not tokens:
                    continue
                value = " ".join(tokens)
            elif name == "id":
                value = self.id_prefix + value if value and self.id_prefix else value
            elif name == "href":
                if tag != "a":
                    continue
                safe = _safe_href(value)
                if safe is None:
                    continue
                value = self.id_prefix_fragment(safe)
            elif name == "src":
                if tag != "img" or not SAFE_IMAGE.match(CONTROL.sub("", value)):
                    continue
                value = CONTROL.sub("", value)
            parts.append(f' {name}="{html.escape(value, quote=True)}"')
        return "".join(parts)

    def id_prefix_fragment(self, href: str) -> str:
        if href.startswith("#") and len(href) > 1 and self.id_prefix:
            return "#" + self.id_prefix + href[1:]
        return href

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if self.skip:
            if tag not in VOID_TAGS:
                self.skip += 1
            return
        attr_text = self._attrs(tag, attrs) if tag in ALLOWED_TAGS else None
        dropped_by_class = tag in ALLOWED_TAGS and attr_text is None
        if tag in DROP_SUBTREE or dropped_by_class:
            if tag not in VOID_TAGS:
                self.skip = 1
            if tag == "script":
                self.show_raw = True
                self.out.append(html.escape(self.get_starttag_text() or "", quote=False))
            return
        if tag not in ALLOWED_TAGS:
            return
        if tag == "img" and " src=" not in attr_text:
            alt = dict(attrs).get("alt") or ""
            self.out.append(f'<span class="img-blocked">{html.escape(alt, quote=False)}</span>')
            return
        self.out.append(f"<{tag}{attr_text}>")
        if tag not in VOID_TAGS:
            self.stack.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag.lower() not in VOID_TAGS:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        tag = tag.lower()
        if self.skip:
            if tag not in VOID_TAGS:
                self.skip -= 1
                if self.show_raw and not self.skip:
                    self.show_raw = False
                    self.out.append(f"&lt;/{tag}&gt;")
            return
        if tag in VOID_TAGS or tag not in self.stack:
            return
        while self.stack:
            top = self.stack.pop()
            self.out.append(f"</{top}>")
            if top == tag:
                break

    def handle_data(self, data):
        if not self.skip or self.show_raw:
            self.out.append(html.escape(data, quote=False))

    def close_all(self) -> str:
        while self.stack:
            self.out.append(f"</{self.stack.pop()}>")
        return "".join(self.out)


def sanitize(markup: str, id_prefix: str = "", drop_classes=()) -> str:
    """Return markup reduced to the allowlist: no scripts, handlers, styles or unsafe URLs.

    Ids and in-page fragment links gain id_prefix; subtrees carrying a drop class are removed.
    """
    parser = _Sanitizer(id_prefix, frozenset(drop_classes))
    parser.feed(markup)
    parser.close()
    return parser.close_all()
