"""Range view: portal range-monitoring data over an in-memory, cookie-seeded session."""

from .service import clear, connect, refresh, status

__all__ = ["clear", "connect", "refresh", "status"]
