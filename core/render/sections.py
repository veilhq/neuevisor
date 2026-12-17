"""Section wrapping and related-section styling."""

import re


def wrap_h2_sections(html: str) -> str:
    """Wrap content between <h2> tags in collapsible <details> elements.

    Each H2 section becomes a <details> with the H2 text as the <summary>,
    allowing users to collapse/expand sections. Only the document's first
    H2 section defaults open (typically "Overview", but templates vary - "Problem", "Context", "Overall Assessment", etc.) - every other section
    starts collapsed, so a freshly opened document leads with its summary
    instead of a wall of expanded content.
    """
    # Section title -> Lucide icon name mapping
    SECTION_ICONS = {
        "overview": "eye",
        "design": "drafting-compass",
        "design details": "drafting-compass",
        "tasks": "square-check-big",
        "acceptance criteria": "clipboard-check",
        "implementation notes": "wrench",
        "implementation": "wrench",
        "pr notes": "git-pull-request",
        "related": "link",
        "problem": "alert-triangle",
        "concept": "lightbulb",
        "open questions": "help-circle",
        "key questions": "help-circle",
        "summary": "file-text",
        "findings": "search",
        "risk summary": "shield-alert",
        "next steps": "arrow-right",
        "next": "arrow-right",
        "references": "book-open",
        "reference links": "book-open",
        "sources": "book-marked",
        "considerations": "scale",
        "examples in codebase": "code",
        "proposed approach": "route",
        "rough solution plan": "route",
        "purpose": "target",
        "best practices": "star",
        "overall assessment": "bar-chart-2",
        "review history": "history",
        "positive notes": "check-circle",
        "maintainability concerns": "activity",
        "suggestions": "sparkles",
        "reviewer status": "users",
        "pattern overview": "layers",
        "key patterns": "layers",
        "directory structure": "folder-tree",
        "information": "info",
        "what users will see": "eye",
        "deploy prerequisites": "clipboard-list",
        "shipping in this release": "package",
    }

    parts = re.split(r'(<h2[^>]*>)', html)

    if len(parts) <= 1:
        return html

    # First part is everything before the first h2 (intro content)
    output = [parts[0]]

    i = 1
    is_first_section = True
    while i < len(parts):
        h2_tag = parts[i]
        # Content after this h2 until the next h2
        content = parts[i + 1] if i + 1 < len(parts) else ""

        # Extract the h2 text and id for the summary
        h2_id_match = re.search(r'id="([^"]*)"', h2_tag)
        h2_id = h2_id_match.group(1) if h2_id_match else ""
        # Get the text between <h2...> and </h2> from the content
        h2_close_match = re.match(r'(.*?)</h2>(.*)', content, re.DOTALL)
        if h2_close_match:
            h2_inner = h2_close_match.group(1)
            section_content = h2_close_match.group(2)
        else:
            h2_inner = ""
            section_content = content

        id_attr = f' id="{h2_id}"' if h2_id else ""
        # Resolve section icon from plain text of heading. Unmapped sections
        # fall back to a neutral "section" glyph (hash) rather than rendering
        # no icon - a bare, un-indented heading sitting next to icon-led ones
        # reads as out of place. hash is the codebase's existing "sections"
        # marker (skills-map), so it stays honest: it signals "a section",
        # never a borrowed category meaning.
        plain_title = re.sub(r'<[^>]+>', '', h2_inner).strip().lower()
        icon_name = SECTION_ICONS.get(plain_title, "hash")
        icon_html = f'<i data-lucide="{icon_name}" class="section-icon"></i>'
        # Only the document's first H2 section defaults open (typically
        # "Overview", but templates vary - Problem, Context, Overall
        # Assessment, etc.) - every other section starts collapsed, so a
        # freshly opened document leads with just its summary rather than
        # a wall of expanded sections.
        open_attr = " open" if is_first_section else ""
        is_first_section = False
        output.append(
            f'<details class="doc-section"{open_attr}{id_attr}>'
            f'<summary class="doc-section-summary">{icon_html}{h2_inner}</summary>'
            f'<div class="doc-section-content">{section_content}</div>'
            f'</details>'
        )
        i += 2

    return "".join(output)


def style_related_section(html: str) -> str:
    """Restyle H2 sections titled 'Related' or 'See Also' into a panel matching the backlinks style.

    Also groups plain-text list items by category prefix (Model, Component, API, Backend, etc.)
    under sub-headers, and restructures each item into a path + description layout.
    """
    def _restructure_categorized_item(li_content, category):
        """Parse a categorized item and restructure into path + description blocks.

        Input patterns:
          Model: `Name` in `file/path.py` - has `field1`, `field2`
          Component: `file/path.js` - description
          API: `file/path.js` - `funcName()` description
          Backend: `file/path.py` - `View1`, `View2` (description)
        """
        # Strip the category prefix (e.g. "Model:" or "Component:") from the raw HTML
        # The prefix appears as plain text before any <code> tags
        text = li_content
        prefix_pattern = re.compile(
            r'^' + re.escape(category) + r':\s*', re.IGNORECASE
        )
        # Strip from the plain-text representation to find where content starts
        plain = re.sub(r'<[^>]+>', '', text).strip()
        prefix_match = prefix_pattern.match(plain)
        if prefix_match:
            # Find the same prefix in the HTML and strip it
            html_prefix = re.compile(
                r'^' + re.escape(category) + r':\s*', re.IGNORECASE
            )
            text = html_prefix.sub('', text.strip(), count=1)

        # Split on em-dash ( - or &#8212;) to separate path from description
        dash_split = re.split(r'\s*(?:\u2014|&#8212;|&mdash;)\s*', text, maxsplit=1)

        path_part = dash_split[0].strip()
        desc_part = dash_split[1].strip() if len(dash_split) > 1 else ""

        result = '<li class="related-item">'
        result += f'<span class="related-item-path">{path_part}</span>'
        if desc_part:
            result += f'<span class="related-item-desc">{desc_part}</span>'
        result += '</li>'
        return result

    def restyle(m):
        title = m.group(1)
        content = m.group(2)
        icon = "git-compare" if title.lower() == "related" else "external-link"
        # Generate id from title (lowercase, spaces to hyphens)
        section_id = title.strip().lower().replace(' ', '-')

        li_items = re.findall(r'<li>(.*?)</li>', content, flags=re.DOTALL)

        CATEGORY_PREFIXES = (
            "Model:", "Component:", "API:", "Backend:", "View:", "Template:",
            "Endpoint:", "Service:", "Middleware:", "Serializer:", "URL:",
        )
        groups = []
        current_group = None

        for li_content in li_items:
            link_match = re.search(r'<a href="([^"]*)"[^>]*>([^<]*)</a>', li_content)
            stripped = re.sub(r'<[^>]+>', '', li_content).strip()

            category = None
            for prefix in CATEGORY_PREFIXES:
                if stripped.startswith(prefix):
                    category = prefix.rstrip(":")
                    break

            if link_match and not category:
                href = link_match.group(1)
                link_text = link_match.group(2)
                display_path = href.replace('/index.html', '.md').lstrip('./')
                item_html = (
                    f'<li><a href="{href}">'
                    f'<i data-lucide="corner-down-right" class="backlink-icon"></i> '
                    f'{link_text}</a>'
                    f'<span class="backlink-path">{display_path}</span></li>'
                )
                group_label = "Links"
            elif category:
                item_html = _restructure_categorized_item(li_content, category)
                group_label = category
            else:
                item_html = f'<li>{li_content}</li>'
                group_label = "Other"

            if current_group and current_group[0] == group_label:
                current_group[1].append(item_html)
            else:
                current_group = (group_label, [item_html])
                groups.append(current_group)

        has_multiple_groups = len(set(g[0] for g in groups)) > 1
        list_html = ""

        if has_multiple_groups:
            for group_label, items in groups:
                list_html += f'<div class="related-group">'
                list_html += f'<div class="related-group-label">{group_label}</div>'
                list_html += f'<ul class="backlinks-list">{"".join(items)}</ul>'
                list_html += f'</div>'
        else:
            all_items = []
            for _, items in groups:
                all_items.extend(items)
            list_html = f'<ul class="backlinks-list">{"".join(all_items)}</ul>'

        return (
            f'<details class="doc-section" open id="{section_id}">'
            f'<summary class="doc-section-summary">{title}</summary>'
            f'<div class="doc-section-content related-section-content">'
            f'{list_html}'
            f'</div>'
            f'</details>'
        )

    html = re.sub(
        r'<details class="doc-section"[^>]*>\s*<summary class="doc-section-summary">\s*(Related(?:\s+Docs)?|References|See Also)\s*</summary>\s*<div class="doc-section-content">(.*?)</div>\s*</details>',
        restyle, html, flags=re.DOTALL | re.IGNORECASE
    )
    return html


def _extract_id(h2_tag):
    """Extract the id attribute from an h2 tag."""
    m = re.search(r'id="([^"]*)"', h2_tag)
    return m.group(1) if m else ""
