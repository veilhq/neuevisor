"""Freeze the datetime clock so old and new cores produce identical stamps."""
import datetime as _dt

FROZEN = _dt.datetime(2026, 12, 17, 12, 0, 0)


class _FrozenDateTime(_dt.datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(*FROZEN.timetuple()[:6])

    @classmethod
    def today(cls):
        return cls.now()

    @classmethod
    def utcnow(cls):
        return cls.now()


class _FrozenDate(_dt.date):
    @classmethod
    def today(cls):
        return cls(FROZEN.year, FROZEN.month, FROZEN.day)


def install() -> None:
    """Replace datetime.datetime and datetime.date; call before importing the core."""
    _dt.datetime = _FrozenDateTime
    _dt.date = _FrozenDate
