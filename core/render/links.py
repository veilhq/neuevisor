"""Link rewriting, citations and sources."""

import re

from config import WORKSPACE_ROOT


def rewrite_md_links(html: str, source_path: str | None = None) -> str:
    """Rewrite href="...something.md" links to point to the generated HTML pages.

    With absolute paths, each link is resolved against the source document's
    directory to produce an absolute /{resolved}/index.html href.
    """
    from pathlib import PurePosixPath as _PP

    # Determine the source document's directory for relative link resolution
    source_dir = _PP(source_path).parent if source_path else _PP(".")

    def rewrite(m):
        full_href = m.group(1)  # href="
        path = m.group(2)       # the relative path without .md

        # Don't touch absolute URLs or anchors
        if path.startswith(('http://', 'https://', '#')):
            return full_href + path + '.md"'

        # Already absolute (starts with /) - just convert .md to /index.html
        if path.startswith('/'):
            clean = path.lstrip('/')
            return full_href + '/' + clean + '/index.html"'

        # Resolve relative path against source document's directory
        resolved = source_dir / path
        # Normalize (resolve .. and .)
        parts = []
        for part in resolved.parts:
            if part == "..":
                if parts:
                    parts.pop()
            elif part != ".":
                parts.append(part)

        if not parts:
            return full_href + '/index.html"'

        abs_href = "/" + "/".join(parts) + "/index.html"
        return full_href + abs_href + '"'

    return re.sub(r'(href=")([^"]+?)\.md"', rewrite, html)


# Matches a run of one or more adjacent bracketed citation numbers: [1], [2][5].
# Anchored on the token itself; surrounding-context guards are applied by the
# caller so array indices and glob patterns inside prose are left alone.
_CITATION_RUN_RE = re.compile(r'(?:\[\d{1,3}\])+')


# A single [N] within a run.
_CITATION_NUM_RE = re.compile(r'\[(\d{1,3})\]')


# Splits HTML into code/non-code segments so citations inside <code>/<pre> are skipped.
_CODE_SEGMENT_RE = re.compile(r'(<pre\b.*?</pre>|<code\b.*?</code>)', re.DOTALL | re.IGNORECASE)


def link_citations(html: str) -> str:
    """Link inline [N] citations to a numbered Sources/References list.

    Convention (see the analysis skill's Source Citation section): a document
    ends with a numbered `## Sources` (or `## References`) list, and every
    substantive claim carries an inline [N] - or grouped [2][5] - referencing
    the matching source number. This transform is a no-op unless such a section
    is present, so ordinary docs that happen to contain [0]-style brackets are
    untouched.

    Two passes:
    1. Tag each numbered source <li> with id="source-N" and a wrapping class so
       the list becomes a link target and can be styled as the sources area.
    2. Rewrite inline [N] tokens in the body into anchor links pointing at the
       matching source-N, skipping anything inside <pre>/<code> and skipping the
       sources list itself (its own numbering must stay plain).

    Runs on flat markdown HTML before section-wrapping, while the Sources
    heading is still a top-level <h2> immediately followed by its <ol>.
    """
    # Locate the Sources/References heading. Everything from here to the next
    # top-level heading (or end of document) is the sources region.
    heading_re = re.compile(
        r'<h2\b[^>]*>\s*(?:<[^>]+>)*\s*(?:Sources|References)\s*(?:</[^>]+>)*\s*</h2>\s*',
        re.IGNORECASE,
    )
    hmatch = heading_re.search(html)
    if not hmatch:
        return html

    # The sources region may contain multiple <ol> lists - the ratified format
    # allows grouping sources under ### sub-headers (Codebase / Live AWS / ...),
    # and markdown restarts <ol> numbering per group. We number every <li> across
    # all lists in the region continuously so [7] resolves to the 7th source
    # overall even when it lives in the second <ol> as its own item 1.
    region_start = hmatch.end()
    next_h2 = re.compile(r'<h[12]\b', re.IGNORECASE).search(html, region_start)
    region_end = next_h2.start() if next_h2 else len(html)

    region = html[region_start:region_end]
    if '<ol' not in region:
        return html

    # --- Pass 1: id each source <li> continuously across every <ol>. ---
    li_counter = [0]

    def _tag_li(m):
        li_counter[0] += 1
        return f'<li id="source-{li_counter[0]}" class="source-item">'

    tagged_region = re.sub(r'<li\b[^>]*>', _tag_li, region)
    tagged_region = re.sub(
        r'<ol\b', '<ol class="sources-list"', tagged_region, flags=re.IGNORECASE
    )
    source_count = li_counter[0]
    if source_count == 0:
        return html

    body_before = html[:region_start]
    body_after = html[region_end:]

    # --- Pass 2: rewrite inline [N] runs in the body, skipping code spans. ---
    def _rewrite_run(m):
        run = m.group(0)
        links = []
        any_matched = False
        for num_m in _CITATION_NUM_RE.finditer(run):
            n = int(num_m.group(1))
            # Only link numbers that actually have a matching source entry.
            if 1 <= n <= source_count:
                any_matched = True
                links.append(
                    f'<a href="#source-{n}" class="citation" '
                    f'data-citation="{n}">{n}</a>'
                )
            else:
                links.append(num_m.group(0))
        # If nothing in the run maps to a real source, leave the original text
        # untouched - don't superscript stray brackets that aren't citations.
        if not any_matched:
            return run
        return f'<sup class="citation-group">{"".join(links)}</sup>'

    def _rewrite_segment(segment: str) -> str:
        return _CITATION_RUN_RE.sub(_rewrite_run, segment)

    # Split on code spans; rewrite only the non-code parts (odd indices are code).
    parts = _CODE_SEGMENT_RE.split(body_before)
    for i in range(0, len(parts), 2):
        parts[i] = _rewrite_segment(parts[i])
    body_before = "".join(parts)

    return body_before + tagged_region + body_after


# Matches a single source <li> tagged by link_citations (id + class source-item).
# Captures the id number and the inner HTML up to the closing </li>.
_SOURCE_ITEM_RE = re.compile(
    r'<li id="source-(\d+)" class="source-item">(.*?)</li>',
    re.DOTALL,
)


# A segment that leads with a <code> span: that code is the ref's source key.
_LEADING_CODE_RE = re.compile(r'^\s*(<code>.*?</code>)(.*)$', re.DOTALL)


def structure_sources(html: str) -> str:
    """Restructure each ## Sources <li> into a stacked, keyed layout.

    The sources convention writes one numbered item per claim, where an item
    may pack several file refs separated by '; ', each ref leading with a
    backtick path (rendered <code>) and trailed by a prose description. Rendered
    flat, that is a wall of run-on text. This transform rebuilds each item's
    inner HTML into stacked sub-rows:

        <li id="source-N" class="source-item">
          <div class="source-ref">
            <code class="source-key">path</code>
            <span class="source-desc">...trailing description...</span>
          </div>
          <div class="source-ref">...next ';'-split ref...</div>
        </li>

    The <li> id stays on the group, so inline [N] citations still resolve to the
    whole source. A segment that does not lead with a <code> path (ADO/web
    sources like "Azure DevOps PR 1162 metadata ...") renders as a single
    description-only row - never mangled. Runs after link_citations (which tags
    the items) and before wrap_h2_sections.
    """
    def _rebuild(m):
        num = m.group(1)
        inner = m.group(2).strip()
        if not inner:
            return m.group(0)

        li_open = f'<li id="source-{num}" class="source-item ref-card">'

        # A source is only a splittable multi-ref manifest when it LEADS with a
        # code path AND every '; '-split segment also leads with a code path.
        # Otherwise '; ' is just sentence punctuation (prose sources like an ADO
        # merge-state explanation: "...metadata: `status:1`; `git branch...`
        # lists only `x` -> `y` ... not merged"), and splitting shreds one
        # sentence into ragged left-aligned fragments. Prose sources render as a
        # single row, untouched.
        segments = [s.strip() for s in inner.split('; ') if s.strip()]
        is_manifest = (
            len(segments) >= 1
            and all(_LEADING_CODE_RE.match(seg) for seg in segments)
        )

        if not is_manifest:
            # Single prose row - keep the whole sentence together. If it happens
            # to start with a code path, still promote just that leading token as
            # the key so a single-ref source stays keyed.
            code_m = _LEADING_CODE_RE.match(inner)
            if code_m and len(segments) == 1:
                key_html = code_m.group(1).replace(
                    '<code>', '<code class="ref-card-key">', 1
                )
                desc_html = re.sub(r'^\s*[\u2014\u2013\-:]\s*', '', code_m.group(2).strip())
                desc_part = (
                    f'<span class="ref-card-desc">{desc_html}</span>' if desc_html else ''
                )
                return li_open + f'<div class="ref-card-ref">{key_html}{desc_part}</div></li>'
            return li_open + f'<div class="ref-card-ref ref-card-ref-prose">{inner}</div></li>'

        # Manifest: each segment is a keyed file ref, stacked under the one card.
        rows = []
        for seg in segments:
            code_m = _LEADING_CODE_RE.match(seg)
            key_html = code_m.group(1).replace('<code>', '<code class="ref-card-key">', 1)
            desc_html = re.sub(r'^\s*[\u2014\u2013\-:]\s*', '', code_m.group(2).strip())
            desc_part = (
                f'<span class="ref-card-desc">{desc_html}</span>' if desc_html else ''
            )
            rows.append(f'<div class="ref-card-ref">{key_html}{desc_part}</div>')

        return li_open + ''.join(rows) + '</li>'

    return _SOURCE_ITEM_RE.sub(_rebuild, html)


def linkify_md_paths(val: str) -> str:
    """Convert .md file paths in meta values (including inside <code> tags) to links."""
    def code_to_link(m):
        path = m.group(1)
        link_path = path
        root_prefix = WORKSPACE_ROOT.name + '/'
        if link_path.startswith(root_prefix):
            link_path = link_path[len(root_prefix):]
        link_path = re.sub(r'\.md$', '/index.html', link_path)
        return f'<a href="/{link_path}">{path}</a>'

    return re.sub(r'<code>([^<]*?\.md)</code>', code_to_link, val)


def convert_bookmark_links(html: str) -> str:
    """Convert standalone links (a <p> containing only an <a>) into bookmark cards.

    Detects patterns like:
        <p><a href="https://example.com">https://example.com</a></p>
        <p><a href="https://example.com">Link Title</a></p>

    Wraps them in a styled bookmark-card container with the URL displayed
    separately from the link text. Only triggers when the <p> contains nothing
    but the link (no surrounding text).
    """
    import re
    from urllib.parse import urlparse

    BOOKMARK_PATTERN = re.compile(
        r'<p>\s*<a\s+href="(https?://[^"]+)"[^>]*>(.*?)</a>\s*</p>',
        re.IGNORECASE | re.DOTALL
    )

    def make_bookmark(m):
        url = m.group(1)
        link_text = m.group(2).strip()
        parsed = urlparse(url)
        domain = parsed.netloc

        # If the link text is just the URL itself, use the domain as the title
        if link_text == url or link_text.startswith("http"):
            title = domain
        else:
            title = link_text

        return (
            f'<a class="bookmark-card" href="{url}" target="_blank" rel="noopener">'
            f'<span class="bookmark-card-title">{title}</span>'
            f'<span class="bookmark-card-url">{domain}{parsed.path if parsed.path != "/" else ""}</span>'
            f'</a>'
        )

    return BOOKMARK_PATTERN.sub(make_bookmark, html)
