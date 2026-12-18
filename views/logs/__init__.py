"""Logs view: list and tail the *.log files of the ecosystem log folder and Neuevisor's own."""

from .files import SOURCES, list_logs, tail_log

__all__ = ["SOURCES", "list_logs", "tail_log"]
