"""Structured (JSON) logging for the TMLScore platform."""

import json
import logging
import sys
from datetime import datetime, timezone
from typing import Any

from app.core.config import settings


class JsonFormatter(logging.Formatter):
    """Format log records as single-line JSON objects for machine parsing."""

    def format(self, record: logging.LogRecord) -> str:
        """Return the log record serialized as one JSON line."""
        entry: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }

        # Include traceback when present.
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)

        # Merge any structured fields attached by the caller.
        extra = getattr(record, "extra_fields", None)
        if isinstance(extra, dict):
            entry.update(extra)

        return json.dumps(entry, ensure_ascii=False)


def setup_logging(level: str | None = None) -> None:
    """Configure the root logger with a JSON formatter on stdout."""
    log_level = (level or settings.LOG_LEVEL or "INFO").upper()

    root = logging.getLogger()
    root.setLevel(log_level)

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())

    # Replace existing handlers so the format is consistent across the app.
    root.handlers = [handler]

    # SQLAlchemy query logging is only useful when debugging.
    if settings.DEBUG:
        logging.getLogger("sqlalchemy.engine").setLevel(logging.INFO)
