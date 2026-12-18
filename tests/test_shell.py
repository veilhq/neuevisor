"""The built shell: size, Content Security Policy hashes, action registry and asset rules."""
import re
import unittest

from tests.support import bootstrap  # noqa: F401  (points config at the fixture tree)

import base64
import hashlib

import config
import shell_build

HOTKEYS = ["z", "m", "w", "+", "-", "0", "Ctrl+F4", "s"]


class Shell(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = shell_build.build_html()
        cls.csp = re.search(r'Content-Security-Policy" content="([^"]+)"', cls.html).group(1)

    def test_fits_the_window_page_limit(self):
        self.assertLess(len(self.html.encode("utf-8")), shell_build.MAX_SHELL_BYTES)

    def test_every_inline_script_is_hashed_in_the_policy(self):
        scripts = re.findall(r"<script>(.*?)</script>", self.html, re.S)
        self.assertGreater(len(scripts), 8)
        for body in scripts:
            digest = base64.b64encode(hashlib.sha256(body.encode("utf-8")).digest()).decode()
            self.assertIn(f"'sha256-{digest}'", self.csp)

    def test_policy_blocks_eval_remote_and_inline_script(self):
        script_src = [p for p in self.csp.split("; ") if p.startswith("script-src")][0]
        self.assertNotIn("unsafe", script_src)
        self.assertNotIn("http", self.csp)
        for needle in ("default-src 'none'", "object-src 'none'", "base-uri 'none'", "form-action 'none'"):
            self.assertIn(needle, self.csp)

    def test_no_remote_resources_are_referenced(self):
        stripped = re.sub(r"http://www\.w3\.org/\d+/svg", "", self.html)
        self.assertEqual(re.findall(r'(?:src|href)="https?://', stripped), [])
        self.assertEqual(re.findall(r"@import\s+url\(\s*['\"]?https?:", stripped), [])

    def test_registry_binds_the_documented_hotkeys(self):
        source = (config.ASSETS_DIR / "js" / "40-actions.js").read_text(encoding="utf-8")
        keys = re.findall(r"act\('[\w-]+', '[^']+', '[\w-]+', \[([^\]]+)\]", source)
        bound = {k.strip().strip("'") for group in keys for k in group.split(",")}
        self.assertTrue(set(HOTKEYS) <= bound, bound)
        self.assertIn("Escape", source)
        self.assertIn("act('settings', 'Open settings', 'sliders', [',']", source)

    def test_load_shell_builds_in_memory_and_falls_back_with_a_notice(self):
        import neuevisor
        from unittest import mock
        html, notice = neuevisor.load_shell()
        self.assertEqual((html, notice), (self.html, None))
        with mock.patch.object(shell_build, "build_html", side_effect=RuntimeError("boom")):
            html, notice = neuevisor.load_shell()
        self.assertIn("boom", notice)
        self.assertTrue(html.lstrip().startswith("<!"))

    def test_only_the_six_kept_screensaver_modes_register(self):
        js = "\n".join(p.read_text(encoding="utf-8") for p in (config.ASSETS_DIR / "js").glob("*.js"))
        found = set(re.findall(r"ssModes(?:\.|\[['\"])([\w-]+)", js)) | set(re.findall(r"ssModes\[['\"]([\w-]+)", self.html))
        found -= {"particles"}
        self.assertEqual({"grid", "glyph-dither", "rorschach", "gl-particles", "gl-dither", "glyph-chase"}, found - {"hasOwnProperty"})

    def test_the_screensaver_tail_loads_after_the_mode_files(self):
        labels = re.findall(r"<!-- ([^>]+?) -->\n<script>", self.html)
        tail = labels.index("hyperkit/screensaver-engine-tail.js")
        for name in ("70-ss-hypergl.js", "75-ss-gl-particles.js", "76-screensaver.js"):
            self.assertLess(labels.index(name), tail)
        self.assertLess(tail, labels.index("90-init.js"))
        self.assertLess(labels.index("hyperkit/screensaver-engine-head.js"), labels.index("71-ss-grid.js"))

    def test_command_bar_layers_are_in_the_shell(self):
        html = (config.ASSETS_DIR / "shell.html").read_text(encoding="utf-8")
        for ident in ("cb-overlay", "cb-input", "help-overlay", "app-launcher"):
            self.assertIn(f'id="{ident}"', html)

    def test_mermaid_is_vendored_and_strict(self):
        self.assertTrue(config.MERMAID_FILE.is_file())
        self.assertIn("securityLevel: 'strict'", (config.ASSETS_DIR / "js" / "35-mermaid.js").read_text(encoding="utf-8"))

    def test_browse_is_a_page_not_an_overlay(self):
        html = self.html
        self.assertNotIn('id="browse-overlay"', html)
        self.assertIn("function openBrowse(", html)
        self.assertIn("var BROWSE_BATCH = ", html)


if __name__ == "__main__":
    unittest.main()
