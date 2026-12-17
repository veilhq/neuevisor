"""Daily scratch journal: one markdown file per day with a time-stamped entry per note."""

from datetime import datetime

import config
from core.docs import write
from core.docs.safe_path import resolve_doc
from core.docs.sync import sync


def today_path(now: datetime | None = None) -> str:
    return f"{config.SCRATCH_FOLDER}/{(now or datetime.now()).strftime('%Y-%m-%d')}.md"


def open_today(now: datetime | None = None) -> dict:
    """Return today's scratch path and a fresh entry heading, creating the journal when it is missing."""
    now = now or datetime.now()
    rel, full = resolve_doc(today_path(now))
    if not full.is_file():
        heading = f"# Scratch {now.strftime('%Y-%m-%d')}\n"
        created = write.save(rel, heading, None)
        if "error" in created:
            return created
        sync([rel])
    return {"path": rel, "entry": new_entry(now)}


def new_entry(now: datetime | None = None) -> str:
    """The time-stamped heading a fresh scratch entry starts with."""
    return f"\n## {(now or datetime.now()).strftime('%H:%M')}\n\n"
