"""Helpers for person names."""


def _initials(name: str) -> str:
    """Extract up to 2 initials from a full name, or pass through short values."""
    name = name.strip()
    if len(name) <= 3:
        return name.upper()
    parts = name.split()
    if len(parts) >= 2:
        return (parts[0][0] + parts[-1][0]).upper()
    return parts[0][0].upper() if parts else "?"
