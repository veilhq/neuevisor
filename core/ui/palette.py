"""Accent palette read from Hypervisor's preferences file (read-only)."""

import json
import sys
from pathlib import Path

import config

if str(config.HYPERKIT_PYTHON_DIR) not in sys.path:
    sys.path.append(str(config.HYPERKIT_PYTHON_DIR))

from palette import GRADIENT_MAPS, build_palette_oklch  # noqa: E402

DEFAULT_ACCENT = "#00ff41"


def read_palette(prefs_file: Path | None = None) -> dict:
    """Accent palette and light-mode flag from the shared preferences; defaults when unreadable."""
    path = Path(prefs_file) if prefs_file else config.HYPERVISOR_PREFERENCES_FILE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    light = data.get("hypervisor-light-mode", "0") == "1"
    name = data.get("hypervisor-gradient-map", "")
    if data.get("hypervisor-theme-mode") == "preset" and name:
        user_maps = data.get("userGradientMaps")
        preset = GRADIENT_MAPS.get(name) or (user_maps.get(name) if isinstance(user_maps, dict) else None)
        if isinstance(preset, dict) and all(k in preset for k in ("accent", "warm", "cool", "comp")):
            return {**{k: preset[k] for k in ("accent", "warm", "cool", "comp")},
                    "semantics": preset.get("semantics"), "ramp": preset.get("ramp"),
                    "mode": "preset", "gradientMap": name, "lightMode": light}
    accent = data.get("hypervisor-accent", DEFAULT_ACCENT)
    try:
        palette = build_palette_oklch(accent, data.get("hypervisor-palette-mode", "split"))
    except (ValueError, TypeError, IndexError, AttributeError):
        palette = build_palette_oklch(DEFAULT_ACCENT, "split")
    return {**palette, "mode": "custom", "lightMode": light}
