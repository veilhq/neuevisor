"""The accent palette: Neuevisor's own theme override when set, otherwise Hypervisor's shared preferences (read-only)."""

import re
import sys
from pathlib import Path

import config
from core.ui import prefs

if str(config.HYPERKIT_PYTHON_DIR) not in sys.path:
    sys.path.append(str(config.HYPERKIT_PYTHON_DIR))

from palette import GRADIENT_MAPS, build_palette_oklch  # noqa: E402

DEFAULT_ACCENT = "#00ff41"
PALETTE_MODES = ("split", "triadic", "analogous", "square", "complement")
THEME_BLOCK = "theme"
HEX = re.compile(r"#[0-9a-fA-F]{6}")
SWATCH_KEYS = ("accent", "warm", "cool", "comp")


def build(mode: str, gradient_map: str, accent: str, palette_mode: str, light: bool, user_maps=None) -> dict:
    """A palette dict for the page: a gradient map preset or a custom accent run through the OKLCH builder."""
    if mode == "preset" and gradient_map:
        preset = GRADIENT_MAPS.get(gradient_map) or (user_maps.get(gradient_map) if isinstance(user_maps, dict) else None)
        if isinstance(preset, dict) and all(k in preset for k in SWATCH_KEYS):
            return {**{k: preset[k] for k in SWATCH_KEYS}, "semantics": preset.get("semantics"), "ramp": preset.get("ramp"),
                    "mode": "preset", "gradientMap": gradient_map, "paletteMode": palette_mode, "lightMode": light}
    try:
        colors = build_palette_oklch(accent, palette_mode)
    except (ValueError, TypeError, IndexError, AttributeError):
        colors = build_palette_oklch(DEFAULT_ACCENT, "split")
    return {**colors, "mode": "custom", "paletteMode": palette_mode, "lightMode": light}


def clean_override(raw) -> dict | None:
    """The valid fields of a stored theme block, or None when it holds no usable choice."""
    if not isinstance(raw, dict):
        return None
    out = {}
    if raw.get("mode") in ("preset", "custom"):
        out["mode"] = raw["mode"]
    if isinstance(raw.get("gradientMap"), str) and raw["gradientMap"] in GRADIENT_MAPS:
        out["gradientMap"] = raw["gradientMap"]
    if isinstance(raw.get("accent"), str) and HEX.fullmatch(raw["accent"]):
        out["accent"] = raw["accent"].lower()
    if raw.get("paletteMode") in PALETTE_MODES:
        out["paletteMode"] = raw["paletteMode"]
    if isinstance(raw.get("lightMode"), bool):
        out["lightMode"] = raw["lightMode"]
    return out if "mode" in out else None


def read_override(own_file: Path | None = None) -> dict | None:
    """Neuevisor's own theme choice, or None while it follows the shared theme."""
    return clean_override(prefs.read_block(THEME_BLOCK, own_file))


def read_shared(prefs_file: Path | None = None) -> dict:
    """The theme fields of Hypervisor's preferences file as one dict (defaults when unreadable)."""
    data = prefs.read_all(Path(prefs_file) if prefs_file else config.HYPERVISOR_PREFERENCES_FILE)
    name = data.get("hypervisor-gradient-map", "")
    custom_accent = data.get("hypervisor-accent", DEFAULT_ACCENT)
    palette_mode = data.get("hypervisor-palette-mode", "split")
    return {"mode": "preset" if data.get("hypervisor-theme-mode") == "preset" and name else "custom",
            "gradientMap": name if isinstance(name, str) else "",
            "accent": custom_accent if isinstance(custom_accent, str) else DEFAULT_ACCENT,
            "paletteMode": palette_mode if palette_mode in PALETTE_MODES else "split",
            "lightMode": data.get("hypervisor-light-mode", "0") == "1",
            "userMaps": data.get("userGradientMaps")}


def effective(prefs_file: Path | None = None, own_file: Path | None = None) -> dict:
    """The theme fields in force and where they come from ('own' override or 'shared')."""
    shared = read_shared(prefs_file)
    own = read_override(own_file)
    if own is None:
        return {**shared, "source": "shared"}
    merged = {**shared, **own}
    if own["mode"] == "preset" and "gradientMap" not in own:
        merged["mode"] = "custom"
    return {**merged, "source": "own"}


def read_palette(prefs_file: Path | None = None, own_file: Path | None = None) -> dict:
    """Accent palette and light-mode flag in force, with the source of the theme; defaults when unreadable."""
    theme = effective(prefs_file, own_file)
    palette = build(theme["mode"], theme["gradientMap"], theme["accent"], theme["paletteMode"], theme["lightMode"], theme["userMaps"])
    return {**palette, "source": theme["source"]}
