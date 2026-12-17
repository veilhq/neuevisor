"""Compare derived convention tables with a reference set of tables."""


def diff_required(derived: dict[str, list[str]], reference: dict[str, list[str]]) -> dict[str, dict[str, list[str]]]:
    """For each key that differs: sections only in the template ('added') and only in the reference ('removed')."""
    out = {}
    for key in sorted(set(derived) | set(reference)):
        a, b = derived.get(key, []), reference.get(key, [])
        added = [s for s in a if s not in b]
        removed = [s for s in b if s not in a]
        if added or removed:
            out[key] = {"added": added, "removed": removed}
    return out


def diff_values(derived: list[str], reference: list[str]) -> dict[str, list[str]] | None:
    """Difference between two value lists, or None when equal."""
    if list(derived) == list(reference):
        return None
    return {"added": [v for v in derived if v not in reference], "removed": [v for v in reference if v not in derived]}
