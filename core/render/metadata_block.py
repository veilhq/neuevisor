"""Metadata block extraction and styling."""

import re
from chips import render_chip
from core.render.links import linkify_md_paths


def extract_metadata_block(html: str) -> str:
    """
    Pull metadata lines (Created, Updated, Tags, Status, Project, ID, etc.)
    from the <ul> immediately after the first <h1> and render them as a
    chip-strip header row that speaks the Pulse visual vocabulary.

    Layout (three columns via grid):
      [WI-XX] [status]     project-tag - topic tags        Updated / Created
    """
    # Match the <h1> plus the <ul> metadata right after it (optionally with a
    # subtitle <p> between). The full <h1> is captured so the title can be
    # wrapped into a flex title-row with the topic tags pulled to its right.
    pattern = re.compile(
        r'(<h1\b[^>]*>.*?</h1>)\s*'            # full h1 (captured)
        r'(<p>.*?</p>\s*)?'                    # optional subtitle paragraph
        r'(<ul>\s*(?:<li>[^<]*?:.*?</li>\s*)+</ul>)',  # metadata list
        re.DOTALL
    )

    KNOWN_KEYS = {"id", "status", "project", "tags", "created", "updated", "related", "type", "assignee", "horizon",
                  "pr author", "pr created", "pr link"}

    def _parse_items(items):
        """Return a dict of key.lower() -> raw value string, plus a list of
        (key, value) tuples for unrecognized keys."""
        parsed = {}
        extras = []
        for item in items:
            item_clean = item.strip()
            for sub in re.split(r'<br\s*/?>', item_clean):
                sub = sub.strip()
                if not sub:
                    continue
                kv = re.match(r'^(?:<strong>)?([^:<]+?)(?:</strong>)?\s*:\s*(.+)$', sub, re.DOTALL)
                if not kv:
                    continue
                key = kv.group(1).strip()
                val = kv.group(2).strip()
                if key.lower() in KNOWN_KEYS:
                    parsed[key.lower()] = val
                else:
                    extras.append((key, val))
        return parsed, extras

    def _display_date(val):
        """Normalize 'YYYY-MM-DDTHH:MM' -> 'YYYY-MM-DD HH:MM' for readability;
        pass through anything else unchanged."""
        m = re.match(r'^(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2})', val)
        return f"{m.group(1)} {m.group(2)}" if m else val

    def _initials(name: str) -> str:
        """Extract up to 2 initials from a full name, or pass through short values."""
        name = name.strip()
        if len(name) <= 3:
            return name.upper()
        parts = name.split()
        if len(parts) >= 2:
            return (parts[0][0] + parts[-1][0]).upper()
        return parts[0][0].upper() if parts else "?"

    def _build_strip(parsed, extras):
        html_parts = ['<div class="doc-header-strip">']

        # --- LEFT: WI + Status + Project + Assignee chips (identity cluster) ---
        chips = []
        wi = parsed.get("id")
        if wi:
            chips.append(render_chip("filled", wi, extra_class="doc-header-chip doc-header-chip-wi"))
        status = parsed.get("status")
        if status:
            status_lower = status.lower()
            is_active = ("progress" in status_lower) or ("discussion" in status_lower)
            status_variant = "filled" if is_active else "outlined-muted"
            status_specific = (
                "doc-header-chip doc-header-chip-status "
                + ("doc-header-chip-status-active" if is_active else "doc-header-chip-status-idle")
            )
            # data-writeback-key marks this chip as click-to-cycle in the desktop app
            chips.append(
                render_chip(
                    status_variant,
                    status,
                    extra_class=status_specific,
                    data_attrs={"writeback-key": "status"},
                )
            )
        assignee = parsed.get("assignee")
        if assignee:
            chips.append(
                render_chip(
                    "outlined-muted",
                    _initials(assignee),
                    extra_class="doc-header-chip doc-header-chip-assignee",
                    data_attrs={"writeback-key": "assignee", "full-value": assignee},
                )
            )
        horizon = parsed.get("horizon")
        if horizon and horizon.lower() != "backlog":
            horizon_variant = "filled" if horizon.lower() == "sprint" else "outlined-accent"
            chips.append(
                render_chip(
                    horizon_variant,
                    horizon,
                    extra_class="doc-header-chip doc-header-chip-horizon",
                )
            )
        # PR author - first-class identity chip for PR-review notes (initials,
        # matching the assignee chip vocabulary) rather than a generic extra row.
        pr_author = parsed.get("pr author")
        if pr_author:
            chips.append(
                render_chip(
                    "outlined-muted",
                    _initials(pr_author),
                    extra_class="doc-header-chip doc-header-chip-pr-author",
                    data_attrs={"full-value": pr_author},
                )
            )
        # PR link - a chip-styled anchor (render_chip only emits a span, so the
        # clickable PR link is built directly, composed on the same chip primitive).
        pr_link = parsed.get("pr link")
        if pr_link:
            m_num = re.search(r'/pullrequest/(\d+)', pr_link)
            pr_label = f"PR {m_num.group(1)}" if m_num else "PR"
            chips.append(
                f'<a class="status-chip status-chip-outlined-accent '
                f'doc-header-chip doc-header-chip-pr-link" href="{pr_link}">{pr_label}</a>'
            )
        html_parts.append('<div class="doc-header-chips">' + "".join(chips) + '</div>')

        # Tags are no longer rendered in the strip - they live in the title row
        # (see _build_tags / the title-row wrap in replace_meta). This keeps the
        # strip's horizontal budget to identity chips + dates, which reflow
        # cleanly on narrow screens instead of wrapping mid-cluster.

        # --- RIGHT: dates + type (Updated -> Created -> PR Created -> Type) ---
        right_entries = []
        for key in ("updated", "created"):
            val = parsed.get(key)
            if val:
                right_entries.append(
                    f'<span class="doc-header-date">'
                    f'<span class="doc-header-date-label">{key.capitalize()}</span>'
                    f'<span class="doc-header-date-value">{_display_date(val)}</span>'
                    f'</span>'
                )
        # PR Created - first-class date entry for PR-review notes, in the date
        # cluster alongside the doc's own Created/Updated rather than a muted extra.
        pr_created = parsed.get("pr created")
        if pr_created:
            right_entries.append(
                f'<span class="doc-header-date doc-header-date-pr-created">'
                f'<span class="doc-header-date-label">PR Created</span>'
                f'<span class="doc-header-date-value">{_display_date(pr_created)}</span>'
                f'</span>'
            )
        type_val = parsed.get("type")
        if type_val:
            right_entries.append(
                f'<span class="doc-header-date doc-header-date-type">'
                f'<span class="doc-header-date-label">Type</span>'
                f'<span class="doc-header-date-value">{type_val}</span>'
                f'</span>'
            )
        html_parts.append('<div class="doc-header-dates">' + "".join(right_entries) + '</div>')

        # --- Non-standard fields (Severity, Affected, etc.) - small block below ---
        # Filter out 'related' (moved to the ## Related section at the bottom).
        if extras:
            html_parts.append('<div class="doc-header-extras">')
            for key, val in extras:
                html_parts.append(
                    f'<div class="doc-header-extra">'
                    f'<span class="doc-header-extra-key">{key}</span>'
                    f'<span class="doc-header-extra-val">{linkify_md_paths(val)}</span>'
                    f'</div>'
                )
            html_parts.append('</div>')

        html_parts.append('</div>')
        return "\n".join(html_parts)

    def _build_tags(parsed):
        """Render topic tags as a right-aligned cluster for the title row.

        All tags are emitted; the client-side overflow module
        (features/doc-tag-overflow.js) measures the available space and
        collapses them title-first: full chips while they fit, a +N chip for
        the remainder, or a single 'N TAGS' blurb when nothing fits. The full
        comma-joined list is stashed in data-doc-tags so the JS can build the
        count and the hover tooltip without re-reading the chips."""
        tags_val = parsed.get("tags")
        if not tags_val:
            return ""
        all_tags = [t.strip() for t in tags_val.split(",") if t.strip()]
        if not all_tags:
            return ""
        import html as _html
        data_attr = _html.escape(", ".join(all_tags), quote=True)
        spans = "".join(
            f'<span class="doc-title-tag">{tag}</span>' for tag in all_tags
        )
        return (
            f'<div class="doc-title-tags" data-doc-tags="{data_attr}">'
            f'{spans}</div>'
        )

    def _build_panel(parsed, extras):
        """Key/value rows for the Info drawer: tags first, then dates, PR
        fields, and any non-standard keys."""
        def row(label, value, stack=False):
            cls = "meta-row meta-row-stack" if stack else "meta-row"
            return f'<div class="{cls}"><dt>{label}</dt><dd>{value}</dd></div>'

        rows = []
        tags_val = parsed.get("tags") or ""
        all_tags = [t.strip() for t in tags_val.split(",") if t.strip()]
        if all_tags:
            spans = "".join(f'<span class="doc-title-tag">{tag}</span>' for tag in all_tags)
            rows.append(row("Tags", f'<span class="doc-meta-tags">{spans}</span>', stack=True))
        for key, label in (("updated", "Updated"), ("created", "Created"),
                           ("pr created", "PR Created")):
            val = parsed.get(key)
            if val:
                rows.append(row(label, _display_date(val)))
        for key, label in (("type", "Type"), ("assignee", "Assignee"),
                           ("horizon", "Horizon"), ("pr author", "PR Author")):
            val = parsed.get(key)
            if val:
                rows.append(row(label, val))
        pr_link = parsed.get("pr link")
        if pr_link:
            m_num = re.search(r'/pullrequest/(\d+)', pr_link)
            pr_label = f"PR {m_num.group(1)}" if m_num else "PR"
            rows.append(row("PR Link", f'<a href="{pr_link}">{pr_label}</a>'))
        for key, val in extras:
            rows.append(row(key, linkify_md_paths(val)))
        return f'<dl class="meta-list">{"".join(rows)}</dl>' if rows else ""

    def _assemble_header(h1_full, subtitle, parsed, extras):
        """Work items keep the title-row tags and the chip strip inline. Other
        docs move their metadata into a hidden source block that toc-meta.js
        mounts in the Info drawer, so the title flows straight into the body."""
        if parsed.get("id") or parsed.get("status"):
            strip = _build_strip(parsed, extras)
            tags_html = _build_tags(parsed)
            if tags_html:
                title_row = f'<div class="doc-title-row">{h1_full}{tags_html}</div>'
            else:
                title_row = h1_full
            return title_row + subtitle + strip
        return h1_full + subtitle + f'<div class="doc-meta-source">{_build_panel(parsed, extras)}</div>'

    def replace_meta(m):
        h1_full = m.group(1)
        subtitle = m.group(2) or ""
        meta_ul = m.group(3)
        items = re.findall(r'<li>(.*?)</li>', meta_ul, re.DOTALL)
        parsed, extras = _parse_items(items)
        # Related is handled by the ## Related section - drop from header row
        parsed.pop("related", None)
        return _assemble_header(h1_full, subtitle, parsed, extras)

    result = pattern.sub(replace_meta, html, count=1)

    # Also handle "Created: ...\nTags: ..." as plain <p> lines after h1 (older docs)
    p_meta_pattern = re.compile(
        r'(<h1\b[^>]*>.*?</h1>)\s*'
        r'(<p>[^<]*?</p>\s*)?'
        r'((?:<p>[A-Z][a-z]+:\s*.+?</p>\s*)+)',
        re.DOTALL
    )

    def replace_p_meta(m):
        h1_full = m.group(1)
        subtitle = m.group(2) or ""
        meta_ps = m.group(3)
        raw_items = re.findall(r'<p>([A-Z][a-z]+:\s*.+?)</p>', meta_ps, re.DOTALL)
        if not raw_items:
            return m.group(0)
        parsed, extras = _parse_items(raw_items)
        parsed.pop("related", None)
        return _assemble_header(h1_full, subtitle, parsed, extras)

    result = p_meta_pattern.sub(replace_p_meta, result, count=1)

    # --- Inject WI-ID badge before H1 title text (if doc has a work item ID) ---
    wi_match = re.search(r'doc-header-chip-wi[^>]*>([^<]+)<', result)
    if wi_match:
        wi_id = wi_match.group(1)
        # Insert parenthesized ID right after the <h1 ...> opening tag
        result = re.sub(
            r'(<h1[^>]*>)',
            rf'\1<span class="doc-header-wi-label">({wi_id})</span> ',
            result,
            count=1,
        )

    return result
