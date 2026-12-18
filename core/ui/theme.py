"""Theme choices made in Neuevisor: validated and saved to the shared theme file every hyper app reads."""

from pathlib import Path

from core.ui import palette

GRADIENT_CHOICES = ("mono", "frost2", "tundra", "nordic", "chase")


def state(theme_file: Path | None = None, legacy: Path | None = None) -> dict:
    """What the settings view shows: the choices in force, the user's own maps and the palette they produce."""
    theme = palette.read_theme(theme_file, legacy)
    return {"mode": theme["mode"], "gradientMap": theme["gradientMap"], "accent": theme["accent"],
            "paletteMode": theme["paletteMode"], "lightMode": theme["lightMode"], "gradientMaps": list(GRADIENT_CHOICES),
            "userMaps": [{"key": k, **m} for k, m in theme["userGradientMaps"].items()],
            "defaultSemantics": dict(palette.theme_prefs.DEFAULT_SEMANTICS),
            "paletteModes": list(palette.PALETTE_MODES), "palette": palette.theme_prefs.build_palette(theme)}


def _saved(write, error: str, theme_file: Path | None, legacy: Path | None) -> dict:
    try:
        write()
    except ValueError:
        return {"ok": False, "error": error}
    except OSError:
        return {"ok": False, "error": "the theme file could not be saved"}
    return {"ok": True, **state(theme_file, legacy)}


def update(values, theme_file: Path | None = None, legacy: Path | None = None) -> dict:
    """Merge valid theme fields into the shared theme file."""
    return _saved(lambda: palette.theme_prefs.write_theme(values, theme_file, legacy), "invalid theme", theme_file, legacy)


def new_map(name, theme_file: Path | None = None, legacy: Path | None = None) -> dict:
    """Save the colors in force as a new named map and switch to it."""
    def write():
        if not isinstance(name, str) or not name.strip():
            raise ValueError("no name")
        entry = palette.theme_prefs.snapshot_map(palette.read_theme(theme_file, legacy), name)
        palette.theme_prefs.save_user_map(None, entry, theme_file, legacy)
    return _saved(write, "the map needs a name", theme_file, legacy)


def save_map(key, entry, theme_file: Path | None = None, legacy: Path | None = None) -> dict:
    """Replace one of the user's maps with edited colors and switch to it."""
    def write():
        if not isinstance(key, str):
            raise ValueError("no key")
        palette.theme_prefs.save_user_map(key, entry, theme_file, legacy)
    return _saved(write, "invalid map", theme_file, legacy)


def delete_map(key, theme_file: Path | None = None, legacy: Path | None = None) -> dict:
    """Remove one of the user's maps; a theme on it moves to the default map."""
    return _saved(lambda: palette.theme_prefs.delete_user_map(key, theme_file, legacy), "unknown map", theme_file, legacy)
