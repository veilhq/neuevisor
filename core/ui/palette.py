"""The accent palette from the ecosystem's shared theme file, and the one-time move of Neuevisor's old theme block into it."""

import sys
from pathlib import Path

import config
from core.ui import prefs

if str(config.HYPERKIT_PYTHON_DIR) not in sys.path:
    sys.path.append(str(config.HYPERKIT_PYTHON_DIR))

import theme_prefs  # noqa: E402

OLD_THEME_BLOCK = "theme"
PALETTE_MODES = theme_prefs.PALETTE_MODES


def migrate(own_file: Path | None = None, theme_file: Path | None = None, legacy: Path | None = None) -> bool:
    """Create the shared theme file once, from Neuevisor's old theme block when it has one; then drop the block.

    True when the shared file was written."""
    old = prefs.read_block(OLD_THEME_BLOCK, own_file)
    initial = {k: v for k, v in old.items() if theme_prefs.valid_update({k: v})}
    try:
        written = theme_prefs.seed(theme_file, legacy, initial or None)
    except OSError:
        return False
    if OLD_THEME_BLOCK in prefs.read_all(own_file):
        try:
            prefs.write_block(OLD_THEME_BLOCK, None, own_file)
        except ValueError:
            pass
    return written


def read_theme(theme_file: Path | None = None, legacy: Path | None = None) -> dict:
    """The shared theme choices in force."""
    return theme_prefs.read_theme(theme_file, legacy)


def read_palette(theme_file: Path | None = None, legacy: Path | None = None) -> dict:
    """Accent palette and light-mode flag in force; defaults when nothing is readable."""
    return theme_prefs.read_palette(theme_file, legacy)
