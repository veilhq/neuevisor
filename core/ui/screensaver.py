"""Screensaver choices that outlive a restart (mode, idle timeout, clock face and the per-mode looks), kept in the preferences file."""

from core.ui import prefs

BLOCK = "screensaver"
MODES = ("glyph-chase", "grid", "glyph-dither", "rorschach", "gl-particles", "gl-dither")
CLOCK_FACES = ("none", "digital-24", "digital-12", "word-clock", "lcd", "flip", "dot-matrix")
PATTERNS = ("trig", "interference", "plasma", "swirl", "lissajous", "tunnel", "kaleidoscope", "inkfold", "inkfold3",
            "seamfold", "iris", "fracture", "phasefold", "logzoom", "inkseam", "superform", "chladni", "chladniknots",
            "spiderweb", "moirerose", "wavecolumns", "wavecolumnspacked", "worley", "worleyseams", "worleytiles",
            "lavalamp", "ridged", "ridgedpulse", "billow", "flow")
CHOICES = {"mode": MODES, "clockFace": CLOCK_FACES, "ditherPattern": PATTERNS,
           "chaseHue": ("morph", "red", "blue"), "chaseBase": ("color", "black", "grey")}
FLAGS = ("palette", "chaseMirror", "gridMouse")
DEFAULTS = {"mode": MODES[0], "idle": 300_000, "clockFace": "digital-24", "ditherPattern": "trig", "chaseHue": "morph",
            "chaseBase": "color", "palette": False, "chaseMirror": False, "gridMouse": True}
DEFAULT_MODE = DEFAULTS["mode"]
DEFAULT_IDLE_MS = DEFAULTS["idle"]
MAX_IDLE_MS = 86_400_000


def _idle(value) -> int | None:
    """An idle timeout in milliseconds (0 turns the idle start off), or None when the value is unusable."""
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        return None
    try:
        ms = int(value)
    except ValueError:
        return None
    return ms if 0 <= ms <= MAX_IDLE_MS else None


def _clean(field, value):
    """The stored form of one setting, or None when the value is not allowed."""
    if field == "idle":
        return _idle(value)
    if field in FLAGS:
        return value if isinstance(value, bool) else None
    return value if value in CHOICES[field] else None


def get(path=None) -> dict:
    """Every saved setting, with defaults for anything missing or invalid."""
    block = prefs.read_block(BLOCK, path)
    out = {}
    for field, default in DEFAULTS.items():
        value = _clean(field, block.get(field))
        out[field] = default if value is None else value
    return {**out, "modes": list(MODES)}


def save(values, path=None) -> dict:
    """Store the given settings; one unknown field or bad value rejects the whole call."""
    if not isinstance(values, dict) or not values or set(values) - set(DEFAULTS):
        return {"ok": False, "error": "invalid screensaver setting"}
    block = {}
    for field, value in values.items():
        clean = _clean(field, value)
        if clean is None:
            return {"ok": False, "error": "invalid " + field}
        block[field] = clean
    try:
        prefs.write_block(BLOCK, {**prefs.read_block(BLOCK, path), **block}, path)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, **get(path)}
