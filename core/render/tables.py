"""Table and list normalization and the core markdown render call."""

import re
from core.render.engine import MD
from core.render.blocks import convert_admonitions, convert_collapsible_sections, convert_mermaid_blocks, label_code_blocks, style_task_lists
from core.render.links import convert_bookmark_links, link_citations, rewrite_md_links, structure_sources
from core.render.metadata_block import extract_metadata_block
from core.render.sections import style_related_section, wrap_h2_sections


_LIST_ITEM_RE = re.compile(r'^\s*(?:\d+[.)]|[-*+])\s')


def separate_glued_lists(md_text: str) -> str:
    """Insert a blank line before a list that directly follows a paragraph line.

    Python-Markdown (core) will not let a list interrupt a paragraph without a
    blank line between them - a very common authoring pattern across the corpus
    (`intro:\\n1. item`) otherwise renders as one run-together paragraph. This
    inserts the required blank line when a list marker line follows a non-blank,
    non-list, non-structural line, so authors can write either way.

    Skips lines inside fenced code blocks so sample code is never rewritten.
    """
    out = []
    lines = md_text.split('\n')
    in_fence = False
    fence_re = re.compile(r'^\s*(```|~~~)')
    for i, line in enumerate(lines):
        if fence_re.match(line):
            in_fence = not in_fence
        if (not in_fence and i > 0 and _LIST_ITEM_RE.match(line)):
            prev = lines[i - 1]
            prev_stripped = prev.strip()
            if (prev_stripped
                    and not _LIST_ITEM_RE.match(prev)
                    and not prev.lstrip().startswith(('#', '|', '>'))):
                out.append('')  # the separator the parser needs
        out.append(line)
    return '\n'.join(out)


def normalize_tables(md_text: str) -> str:
    """Collapse blank lines *interior* to markdown table blocks.

    Some documents are double-spaced (blank line between every line). The markdown
    tables extension requires table rows to be contiguous, so we detect table blocks
    and strip blank lines that sit *between two table rows* to let the parser
    recognize them.

    A blank line is only interior - and therefore droppable - when another table
    row follows it. A blank that is followed by non-table content marks the end of
    the table and must be preserved; dropping it would glue the next block (e.g. a
    following '## Sources' heading) onto the table, causing the parser to absorb it
    as a trailing table row.
    """
    lines = md_text.split('\n')
    result = []
    table_buf = []
    pending_blanks = []  # blank lines held while inside a table, fate undecided
    in_table = False

    for line in lines:
        stripped = line.strip()
        is_table_line = stripped.startswith('|') and stripped.endswith('|')

        if is_table_line:
            if not in_table:
                in_table = True
                table_buf = []
            # A table row after held blanks confirms those blanks were interior;
            # drop them (do not re-emit) so the rows stay contiguous.
            pending_blanks = []
            table_buf.append(line)
        elif stripped == '' and in_table:
            # Blank inside a table - hold it; only drop if a table row follows.
            pending_blanks.append(line)
        else:
            # Non-table, non-blank line: the table has ended. Flush its rows,
            # then re-emit any held blanks as the separator before this line.
            if in_table:
                result.extend(table_buf)
                result.extend(pending_blanks)
                table_buf = []
                pending_blanks = []
                in_table = False
            result.append(line)

    # Flush any remaining table buffer at end of file (trailing blanks dropped).
    if table_buf:
        result.extend(table_buf)

    return '\n'.join(result)


def render_markdown(md_text: str, source_path: str | None = None) -> tuple[str, str]:
    """Convert markdown text to post-processed HTML. Returns (html, toc_html).

    Args:
        md_text: Raw markdown content.
        source_path: Relative path to the source .md file (e.g. "work/to-do/item/story.md").
                     When provided, task list items get data-src/data-line attributes for write-back.
    """
    md_text = normalize_tables(md_text)
    md_text = separate_glued_lists(md_text)
    MD.reset()
    html = MD.convert(md_text)
    toc_html = getattr(MD, 'toc', '')
    return post_process(html, source_path=source_path, md_text=md_text), toc_html


# ---------------------------------------------------------------------------
# HTML post-processing - transform raw MD output into structured layout
# ---------------------------------------------------------------------------

def post_process(html: str, source_path: str | None = None, md_text: str | None = None) -> str:
    """Transform flat markdown HTML into structured document layout."""
    html = rewrite_md_links(html, source_path=source_path)
    html = link_citations(html)
    html = structure_sources(html)
    html = extract_metadata_block(html)
    html = convert_admonitions(html)
    html = convert_collapsible_sections(html)
    html = wrap_h2_sections(html)
    html = style_related_section(html)
    html = convert_mermaid_blocks(html)
    html = label_code_blocks(html)
    html = style_task_lists(html, source_path=source_path, md_text=md_text)
    html = convert_bookmark_links(html)
    return html
