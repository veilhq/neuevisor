"""Render package: admonitions, code blocks, section wrapping, links, tables and mermaid."""
import unittest

from tests.support import bootstrap  # noqa: F401

from core.render.blocks import convert_admonitions, label_code_blocks
from core.render.sections import wrap_h2_sections
from core.render.tables import render_markdown, separate_glued_lists


class Blocks(unittest.TestCase):
    def test_admonition_becomes_titled_box(self):
        html = convert_admonitions("<blockquote><p>[!NOTE]\nhello</p></blockquote>")
        self.assertIn("admonition-note", html)
        self.assertIn("hello", html)
        self.assertNotIn("[!NOTE]", html)

    def test_code_block_is_labeled_with_its_language(self):
        html = label_code_blocks('<pre><code class="language-python">x=1</code></pre>')
        self.assertIn('<span class="code-lang">python</span>', html)


class Sections(unittest.TestCase):
    def test_h2_sections_wrap_and_first_opens(self):
        html = wrap_h2_sections("<h1>T</h1><h2>Overview</h2><p>a</p><h2>Tasks</h2><p>b</p>")
        self.assertEqual(html.count('<details class="doc-section"'), 2)
        self.assertIn('<details class="doc-section" open>', html)
        self.assertIn("Tasks", html)


class Tables(unittest.TestCase):
    def test_glued_list_is_separated_from_text(self):
        self.assertEqual(separate_glued_lists("text\n- a\n- b\n"), "text\n\n- a\n- b\n")

    def test_table_renders(self):
        html, _ = render_markdown("# T\n\n| a | b |\n|---|---|\n| 1 | 2 |\n")
        self.assertIn("<table", html)
        self.assertIn("<td>1</td>", html)


class Pipeline(unittest.TestCase):
    def test_md_link_is_rewritten_and_mermaid_wrapped(self):
        html, _ = render_markdown("# T\n\n## Overview\n\nHi [x](other.md)\n\n```mermaid\ngraph TD\n```\n")
        self.assertIn('href="/other/index.html"', html)
        self.assertIn('<pre class="mermaid">graph TD</pre>', html)
        self.assertIn('id="overview"', html)


if __name__ == "__main__":
    unittest.main()
