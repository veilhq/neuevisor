"""Theme choices made in Neuevisor: validated and saved to the shared theme file every hyper app reads."""

from pathlib import Path

from core.ui import palette

GRADIENT_CHOICES = ("mono", "frost2", "tundra", "nordic", "chase")


def state(theme_file: Path | None = None, legacy: Path | None = None) -> dict:
    """What the settings view shows: the choices in force and the palette they produce."""
    theme = palette.read_theme(theme_file, legacy)
    return {"mode": theme["mode"], "gradientMap": theme["gradientMap"], "accent": theme["accent"],
            "paletteMode": theme["paletteMode"], "lightMode": theme["lightMode"], "gradientMaps": list(GRADIENT_CHOICES),
            "paletteModes": list(palette.PALETTE_MODES), "palette": palette.theme_prefs.build_palette(theme)}


def update(values, theme_file: Path | None = None, legacy: Path | None = None) -> dict:
    """Merge valid theme fields into the shared theme file."""
    try:
        palette.theme_prefs.write_theme(values, theme_file, legacy)
    except ValueError:
        return {"ok": False, "error": "invalid theme"}
    except OSError:
        return {"ok": False, "error": "the theme file could not be saved"}
    return {"ok": True, **state(theme_file, legacy)}
