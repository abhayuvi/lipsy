"""Logging: readable console/file output plus machine-readable JSON lines."""

from __future__ import annotations

import json
import logging
import sys
import time
from pathlib import Path
from typing import Any

ROOT_LOGGER = "lipsy"


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, Any] = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(record.created))
            + f".{int(record.msecs):03d}Z",
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        if data := getattr(record, "data", None):
            entry["data"] = data
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry, ensure_ascii=False, default=str)


class TextFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        text = super().format(record)
        if data := getattr(record, "data", None):
            text += " | " + json.dumps(data, ensure_ascii=False, default=str)
        return text


def setup_logging(log_dir: Path | None = None, name: str = "app") -> None:
    """Configure the ``lipsy`` logger. Safe to call repeatedly."""
    logger = logging.getLogger(ROOT_LOGGER)
    logger.setLevel(logging.DEBUG)
    logger.propagate = False
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()
    text = TextFormatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s")

    console = logging.StreamHandler(sys.stdout)
    console.setLevel(logging.INFO)
    console.setFormatter(text)
    logger.addHandler(console)

    if log_dir is None:
        return
    log_dir.mkdir(parents=True, exist_ok=True)
    for filename, formatter in ((f"{name}.log", text), (f"{name}.jsonl", JsonFormatter())):
        handler = logging.FileHandler(log_dir / filename, encoding="utf-8")
        handler.setFormatter(formatter)
        logger.addHandler(handler)


def log(logger: logging.Logger, msg: str, /, level: int = logging.INFO, **data: Any) -> None:
    """Log a message with structured fields."""
    logger.log(level, msg, extra={"data": data})
