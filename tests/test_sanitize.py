"""Allowlist sanitizer: scripts, handlers, styles and unsafe URLs never survive."""
import unittest

from tests.support import bootstrap  # noqa: F401

from core.render.sanitize import sanitize


class Sanitize(unittest.TestCase):
    def test_script_and_style_subtrees_are_removed(self):
        out = sanitize("<p>a</p><script>alert(1)</script><style>p{x:y}</style><p>b</p>")
        self.assertNotIn("<script", out)
        self.assertNotIn("<style", out)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", out)
        self.assertNotIn("p{x:y}", out)
        self.assertTrue(out.startswith("<p>a</p>") and out.endswith("<p>b</p>"))

    def test_event_handlers_and_style_attributes_are_removed(self):
        out = sanitize('<b onclick="x()" style="color:red" class="k">b</b><img src=x onerror=alert(2) alt="pic">')
        self.assertNotIn("onclick", out)
        self.assertNotIn("style", out)
        self.assertNotIn("onerror", out)
        self.assertIn('<b>b</b>', out)
        self.assertIn("img-blocked", out)

    def test_only_renderer_class_names_survive(self):
        out = sanitize('<div class="overlay row doc-section admonition-note" id="app">x</div>', "doc-")
        self.assertEqual(out, '<div class="doc-section admonition-note" id="doc-app">x</div>')

    def test_unsafe_urls_are_dropped(self):
        for href in ("javascript:alert(1)", " JaVa\tScript:alert(1)", "data:text/html,x", "vbscript:x", "file:///c:/x"):
            self.assertNotIn("href", sanitize(f'<a href="{href}">x</a>'), href)
        for href in ("https://example.com/a", "mailto:a@b.c", "#frag", "../other.md", "/x/index.html"):
            self.assertIn("href", sanitize(f'<a href="{href}">x</a>'), href)

    def test_images_only_as_inline_raster_data(self):
        ok = sanitize('<img src="data:image/png;base64,AAAA" alt="a">')
        self.assertIn("<img", ok)
        for src in ("https://x.y/a.png", "data:image/svg+xml;base64,AAAA", "javascript:x"):
            self.assertNotIn("<img", sanitize(f'<img src="{src}">'), src)

    def test_dangerous_containers_are_removed_with_content(self):
        for tag in ("iframe", "object", "embed", "svg", "form", "template", "button", "math"):
            self.assertEqual(sanitize(f"<{tag}><p>inside</p></{tag}>after"), "after", tag)

    def test_ids_and_fragments_are_prefixed(self):
        out = sanitize('<h3 id="a">A</h3><a href="#a">go</a><a href="https://x.y/#a">ext</a>', id_prefix="doc-")
        self.assertIn('id="doc-a"', out)
        self.assertIn('href="#doc-a"', out)
        self.assertIn('href="https://x.y/#a"', out)

    def test_drop_classes_remove_the_subtree(self):
        out = sanitize('<div class="doc-title-row"><h1>T</h1></div><p>kept</p>', drop_classes=("doc-title-row",))
        self.assertEqual(out, "<p>kept</p>")

    def test_output_is_balanced_and_text_escaped(self):
        self.assertEqual(sanitize("<p>1 < 2 & <b>x"), "<p>1 &lt; 2 &amp; <b>x</b></p>")
        self.assertEqual(sanitize("</div><p>a</p></span>"), "<p>a</p>")

    def test_comments_and_unknown_tags_are_dropped(self):
        self.assertEqual(sanitize("<!-- x --><blink>hi</blink><custom-tag>z</custom-tag>"), "hiz")


if __name__ == "__main__":
    unittest.main()
