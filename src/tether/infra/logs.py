"""Logging (SDD 14.3): readable lines on the console, JSON lines in a rotating file.

Every line logged while handling a request or an operation carries its id
(bind_ids), so one action can be followed across the log.
"""

import logging
import logging.handlers
import re
import sys
import uuid
from collections.abc import MutableMapping
from pathlib import Path
from typing import Any

import structlog

LOG_FILE = "tether.log"
MAX_BYTES = 10 * 1024 * 1024
BACKUPS = 4  # tether.log plus 4 rotated files: 5 files of 10 MB
_HANDLER_TAG = "_tether_handler"

SECRET_KEY = re.compile(r"(key|token|secret|passw|auth|cookie|credential|bearer|session_id)", re.IGNORECASE)
MAX_VALUE = 200
REDACTED = "[redacted]"
_QUIET = ("anthropic", "httpx2", "httpcore2")
"""Libraries that write whole requests to the log at DEBUG: the text of a session, and headers with a key."""
_TRUSTED = {"level", "logger", "timestamp", "request_id", "operation_id", "exception"}


_TRACEBACKS = structlog.processors.ExceptionRenderer(structlog.tracebacks.ExceptionDictTransformer(show_locals=False))
"""An error with where it happened, and without the values of the variables there: they hold messages, tokens and
passwords, and the default writes them all."""


def _clean(key: str, value: Any) -> Any:
    if SECRET_KEY.search(key):
        return REDACTED
    if isinstance(value, dict):
        return {str(k): _clean(str(k), v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_clean(key, v) for v in value]
    if isinstance(value, str) and len(value) > MAX_VALUE:
        return f"{value[:MAX_VALUE]}…[{len(value) - MAX_VALUE} more characters]"
    return value


def redact(_logger: Any, _method: str, event_dict: MutableMapping[str, Any]) -> MutableMapping[str, Any]:
    """Remove secrets and cut long values before anything is written (NFR-PRIV-01).

    Any field named like a secret (token, api_key, password, cookie, ...) is
    replaced, at any depth; any string over 200 characters is cut. Message
    text is never passed to the logger in the first place.
    """
    for key in list(event_dict):
        if key not in _TRUSTED:
            event_dict[key] = _clean("" if key == "event" else key, event_dict[key])
    return event_dict


def shared_processors() -> list[Any]:
    return [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        redact,
    ]


def configure_logging(level: str = "INFO", log_dir: Path | None = None, console_level: str | None = None) -> None:
    """Send structlog and standard-library logs (uvicorn included) to the console and, if given, a log folder.

    `console_level` lets the console be quieter than the file (the CLI shows warnings only, the file keeps everything
    `level` allows). Safe to call more than once: it replaces the handlers it added before.
    """
    chain = shared_processors()
    structlog.configure(
        processors=[*chain, structlog.stdlib.ProcessorFormatter.wrap_for_formatter],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=False,
    )
    root = logging.getLogger()
    for handler in [h for h in root.handlers if getattr(h, _HANDLER_TAG, False)]:
        root.removeHandler(handler)
        handler.close()

    console = logging.StreamHandler(sys.stderr)
    if console_level:
        console.setLevel(console_level)
    console.setFormatter(
        structlog.stdlib.ProcessorFormatter(
            foreign_pre_chain=chain,
            processors=[
                structlog.stdlib.ProcessorFormatter.remove_processors_meta,
                structlog.dev.ConsoleRenderer(colors=sys.stderr.isatty()),
            ],
        )
    )
    handlers: list[logging.Handler] = [console]

    if log_dir is not None:
        log_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        path = log_dir / LOG_FILE
        path.touch(mode=0o600, exist_ok=True)
        path.chmod(0o600)
        file = logging.handlers.RotatingFileHandler(path, maxBytes=MAX_BYTES, backupCount=BACKUPS, encoding="utf-8")
        file.setFormatter(
            structlog.stdlib.ProcessorFormatter(
                foreign_pre_chain=chain,
                processors=[
                    structlog.stdlib.ProcessorFormatter.remove_processors_meta,
                    _TRACEBACKS,
                    structlog.processors.JSONRenderer(),
                ],
            )
        )
        handlers.append(file)

    for handler in handlers:
        setattr(handler, _HANDLER_TAG, True)
        root.addHandler(handler)
    root.setLevel(level)
    for name in _QUIET:
        logging.getLogger(name).setLevel(logging.WARNING)


def get_logger(name: str | None = None) -> Any:
    return structlog.stdlib.get_logger(name)


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def bind_ids(*, request_id: str | None = None, operation_id: str | None = None) -> None:
    """Attach ids to every following log line in this context (a request, a job, an operation)."""
    ids = {k: v for k, v in {"request_id": request_id, "operation_id": operation_id}.items() if v}
    structlog.contextvars.bind_contextvars(**ids)


def clear_ids() -> None:
    structlog.contextvars.clear_contextvars()
