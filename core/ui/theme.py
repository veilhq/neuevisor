"""Theme choices made in Neuevisor: validated, saved as an override block, or cleared to follow the shared theme."""

from pathlib import Path

from core.ui import palette, prefs

GRADIENT_CHOICES = ("frost2", "tundra", "nordic", "chase")


def state(prefs_file: Path | None = None, own_file: Path | None = None) -> dict:
    """What the settings view shows: the choices in force, their source and the palette they produce."""
    theme = palette.effective(prefs_file, own_file)
    return {"source": theme["source"], "mode": theme["mode"], "gradientMap": theme["gradientMap"], "accent": theme["accent"],
            "paletteMode": theme["paletteMode"], "lightMode": theme["lightMode"], "gradientMaps": list(GRADIENT_CHOICES),
            "paletteModes": list(palette.PALETTE_MODES),
            "palette": palette.read_palette(prefs_file, own_file)}


def _valid(values: dict) -> bool:
    """True when values holds at least one field and every field is a known choice."""
    checks = {"mode": lambda v: v in ("preset", "custom"), "gradientMap": lambda v: v in palette.GRADIENT_MAPS,
              "accent": lambda v: isinstance(v, str) and palette.HEX.fullmatch(v) is not None,
              "paletteMode": lambda v: v in palette.PALETTE_MODES, "lightMode": lambda v: isinstance(v, bool)}
    return bool(values) and all(k in checks and checks[k](v) for k, v in values.items())


def update(values, prefs_file: Path | None = None, own_file: Path | None = None) -> dict:
    """Merge valid theme fields into the override, seeding it from the theme in force on the first edit."""
    if not isinstance(values, dict) or not _valid(values):
        return {"ok": False, "error": "invalid theme"}
    current = palette.effective(prefs_file, own_file)
    seed = {k: current[k] for k in ("accent", "paletteMode", "lightMode")}
    if current["gradientMap"] in palette.GRADIENT_MAPS:
        seed.update(mode=current["mode"], gradientMap=current["gradientMap"])
    else:
        seed["mode"] = "custom"
    merged = palette.clean_override({**seed, **values})
    if merged["mode"] == "preset" and "gradientMap" not in merged:
        return {"ok": False, "error": "choose a gradient map"}
    try:
        prefs.write_block(palette.THEME_BLOCK, merged, own_file)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, **state(prefs_file, own_file)}


def follow_shared(prefs_file: Path | None = None, own_file: Path | None = None) -> dict:
    """Remove the override so the palette comes from Hypervisor's preferences again."""
    try:
        prefs.write_block(palette.THEME_BLOCK, None, own_file)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, **state(prefs_file, own_file)}
