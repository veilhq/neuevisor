"""Rotating file logging into the per-user log folder."""

import logging
from logging.handlers import RotatingFileHandler

import config

_FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"
_configured: dict[str, logging.Logger] = {}


def get_logger(name: str) -> logging.Logger:
    """Logger that writes to <log folder>/<name>.log; the folder is created on first use."""
    if name in _configured:
        return _configured[name]
    logger = logging.getLogger(f"neuevisor.{name}")
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        try:
            config.LOG_DIR.mkdir(parents=True, exist_ok=True)
            handler = RotatingFileHandler(
                config.LOG_DIR / f"{name}.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8"
            )
            handler.setFormatter(logging.Formatter(_FORMAT))
            logger.addHandler(handler)
        except OSError:
            logger.addHandler(logging.NullHandler())
    logger.propagate = False
    _configured[name] = logger
    return logger
