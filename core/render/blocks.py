"""Admonitions, collapsibles, mermaid, code labels and task lists."""

import re
import html as html_mod


def convert_admonitions(html: str) -> str:
    """Convert GitHub-style admonition blockquotes into styled callout boxes.

    Detects patterns like:
        > [!NOTE]
        > This is a note about something.

    Supported types: NOTE, TIP, WARNING, CAUTION, IMPORTANT

    The markdown engine may combine adjacent blockquotes into a single <blockquote>
    with multiple <p> tags, so we handle both single and multi-paragraph cases.
    """
    ADMONITION_ICONS = {
        "NOTE": "info",
        "TIP": "lightbulb",
        "WARNING": "alert-triangle",
        "CAUTION": "alert-octagon",
        "IMPORTANT": "alert-circle",
    }

    ADMONITION_PATTERN = re.compile(
        r'\[!(NOTE|TIP|WARNING|CAUTION|IMPORTANT)\]\s*(?:<br\s*/?>|\n)?\s*',
        re.IGNORECASE
    )

    def process_blockquote(m):
        """Process a single <blockquote> that may contain one or more admonitions."""
        inner = m.group(1)

        # Check if this blockquote contains any admonition markers
        if not ADMONITION_PATTERN.search(inner):
            return m.group(0)  # Not an admonition, leave as-is

        # Split on <p> boundaries to handle each paragraph
        paragraphs = re.split(r'</p>\s*<p>', inner)
        result_parts = []

        for para in paragraphs:
            # Clean up leading/trailing <p> tags from the split
            para_clean = re.sub(r'^\s*<p>\s*', '', para)
            para_clean = re.sub(r'\s*</p>\s*$', '', para_clean)

            # Further split on <br> or newlines in case the markdown engine
            # merged consecutive admonitions into a single paragraph.
            segments = re.split(r'(?:<br\s*/?>|\n)\s*(?=\[!(?:NOTE|TIP|WARNING|CAUTION|IMPORTANT)\])', para_clean, flags=re.IGNORECASE)

            for segment in segments:
                segment = segment.strip()
                if not segment:
                    continue

                adm_match = ADMONITION_PATTERN.match(segment)
                if adm_match:
                    admonition_type = adm_match.group(1).upper()
                    # Content may contain <br> for multi-line within the same admonition
                    content = segment[adm_match.end():].strip()
                    # Convert remaining <br> to paragraph breaks for cleaner rendering
                    content = re.sub(r'\s*<br\s*/?>\s*', '</p><p>', content)
                    icon = ADMONITION_ICONS.get(admonition_type, "info")
                    css_class = admonition_type.lower()
                    label = admonition_type.capitalize()

                    result_parts.append(
                        f'<div class="admonition admonition-{css_class}">'
                        f'<div class="admonition-title">'
                        f'<i data-lucide="{icon}" class="admonition-icon"></i> {label}</div>'
                        f'<div class="admonition-content"><p>{content}</p></div>'
                        f'</div>'
                    )
                else:
                    # Non-admonition content - append to the previous admonition if possible
                    if result_parts and result_parts[-1].endswith('</div></div>'):
                        last = result_parts[-1]
                        insert_point = last.rfind('</div></div>')
                        result_parts[-1] = last[:insert_point] + f'<p>{segment}</p></div></div>'
                    else:
                        result_parts.append(f'<blockquote><p>{segment}</p></blockquote>')

        return '\n'.join(result_parts)

    # Match all blockquotes and process them
    html = re.sub(
        r'<blockquote>\s*(.*?)\s*</blockquote>',
        process_blockquote, html, flags=re.DOTALL
    )

    return html


def convert_collapsible_sections(html: str) -> str:
    """Convert +++ markers into <details>/<summary> collapsible sections.

    Markdown pattern:
        +++ Section Title
        Content here...
        +++

    Rendered HTML input (after markdown processing):
        <p>+++ Section Title</p>
        <p>Content...</p>
        <p>+++</p>

    The opening +++ can also appear as the start of a paragraph with content following.
    """
    # Match <p>+++ Title</p> ... <p>+++</p> blocks
    def replace_collapsible(m):
        title = m.group(1).strip()
        content = m.group(2).strip()
        return (
            f'<details class="collapsible">'
            f'<summary class="collapsible-title">{title}</summary>'
            f'<div class="collapsible-content">{content}</div>'
            f'</details>'
        )

    html = re.sub(
        r'<p>\+\+\+\s+(.+?)</p>\s*(.*?)\s*<p>\+\+\+</p>',
        replace_collapsible, html, flags=re.DOTALL
    )

    return html


def convert_mermaid_blocks(html: str) -> str:
    """Convert mermaid code blocks into <pre class="mermaid"> for client-side rendering.

    Since codehilite strips the 'mermaid' language identifier, we detect mermaid
    blocks by their content patterns (erDiagram, flowchart, sequenceDiagram, etc.)
    in generic highlight blocks that have no syntax-highlighted spans.
    """
    # Mermaid diagram type keywords that appear at the start of the code
    mermaid_keywords = (
        'erDiagram', 'flowchart', 'sequenceDiagram', 'classDiagram',
        'stateDiagram', 'gantt', 'pie', 'gitgraph', 'mindmap', 'timeline',
        'graph ', 'graph\n', 'C4Context', 'C4Container', 'C4Component',
        'C4Deployment', 'journey', 'quadrantChart', 'xychart-beta',
        'block-beta', 'sankey-beta', 'packet-beta',
    )

    def maybe_mermaid(m):
        raw = m.group(1)
        # Only match blocks with no Pygments syntax spans (unrecognized language)
        if '<span class="' in raw and 'class="mermaid"' not in raw:
            return m.group(0)
        text = html_mod.unescape(raw.strip())
        # Check if content starts with a mermaid keyword
        if any(text.startswith(kw) for kw in mermaid_keywords):
            return f'<div class="mermaid-wrap"><pre class="mermaid">{text}</pre></div>'
        return m.group(0)

    # Match generic codehilite output: <div class="highlight"><pre><span></span><code>...</code></pre></div>
    html = re.sub(
        r'<div class="highlight"><pre><span></span><code>(.*?)</code></pre></div>',
        maybe_mermaid, html, flags=re.DOTALL
    )
    return html


def label_code_blocks(html: str) -> str:
    """Add a language label to fenced code blocks based on codehilite classes."""
    lang_map = {
        "python": "python", "javascript": "javascript", "jsx": "jsx",
        "typescript": "typescript", "tsx": "tsx", "bash": "bash",
        "shell": "shell", "sql": "sql", "json": "json", "yaml": "yaml",
        "html": "html", "css": "css", "terraform": "terraform",
        "hcl": "hcl", "markdown": "markdown", "text": "text",
        "nix": "nix",
    }

    def add_label(m):
        pre_tag = m.group(0)
        # Try to find language from class
        cls_match = re.search(r'class="[^"]*\blanguage-(\w+)', pre_tag)
        if not cls_match:
            cls_match = re.search(r'class="[^"]*\bhighlight (\w+)', pre_tag)
        if not cls_match:
            # Check inside <code> tag
            code_cls = re.search(r'<code class="[^"]*\blanguage-(\w+)', pre_tag)
            if code_cls:
                cls_match = code_cls

        if cls_match:
            lang = cls_match.group(1).lower()
            label = lang_map.get(lang, lang)
            return f'<div class="code-block"><span class="code-lang">{label}</span>{pre_tag}</div>'
        return f'<div class="code-block">{pre_tag}</div>'

    return re.sub(r'<div class="highlight"><pre>.*?</pre></div>|<pre><code.*?</code></pre>',
                  add_label, html, flags=re.DOTALL)


def style_task_lists(html: str, source_path: str | None = None, md_text: str | None = None) -> str:
    """Convert [ ] and [x] checkbox patterns into styled elements.

    When source_path and md_text are provided, each task <li> gets data-src and
    data-line attributes so the desktop app can write changes back to the source file.
    """
    # Build an ordered list of source line numbers for task items.
    # Tasks appear in the HTML in the same order as in the source markdown,
    # so we can pair them by index.
    task_line_numbers = []
    if source_path and md_text:
        for line_num, line in enumerate(md_text.splitlines()):
            stripped = line.strip()
            if stripped.startswith('- [ ] ') or stripped.startswith('- [x] ') or stripped.startswith('- [X] '):
                task_line_numbers.append(line_num)

    task_index = [0]  # mutable counter for closure

    # Scan through the HTML, replacing task <li> elements in order
    result = []
    pos = 0
    open_pattern = re.compile(r'<li>\s*(?:<p>)?\s*\[ \]\s*')
    done_pattern = re.compile(r'<li>\s*(?:<p>)?\s*\[x\]\s*', re.IGNORECASE)

    while pos < len(html):
        open_match = open_pattern.search(html, pos)
        done_match = done_pattern.search(html, pos)

        # Find the earliest match
        match = None
        is_open = True
        if open_match and done_match:
            if open_match.start() <= done_match.start():
                match = open_match
                is_open = True
            else:
                match = done_match
                is_open = False
        elif open_match:
            match = open_match
            is_open = True
        elif done_match:
            match = done_match
            is_open = False

        if not match:
            result.append(html[pos:])
            break

        # Append everything before this match
        result.append(html[pos:match.start()])

        # Add data attributes if we have source info for this task
        data_attrs = ""
        if source_path and task_index[0] < len(task_line_numbers):
            line_num = task_line_numbers[task_index[0]]
            data_attrs = f' data-src="{source_path}" data-line="{line_num}"'
        task_index[0] += 1

        if is_open:
            result.append(f'<li class="task task-open"{data_attrs}><span class="task-box">&#9744;</span> ')
        else:
            result.append(f'<li class="task task-done"{data_attrs}><span class="task-box">&#9745;</span> ')

        pos = match.end()

    return "".join(result)
