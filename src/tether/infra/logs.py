"""Logging (SDD 14.3): readable lines on the console, JSON lines in a rotating file.

Every line logged while handling a request or an operation carries its id
(bind_ids), so one action can be followed across the log.
"""

import logging
import logging.handlers
import sys
import uuid
from pathlib import Path
from typing import Any

import structlog

LOG_FILE = "tether.log"
MAX_BYTES = 10 * 1024 * 1024
BACKUPS = 4  # tether.log plus 4 rotated files: 5 files of 10 MB
_HANDLER_TAG = "_tether_handler"


def shared_processors() -> list[Any]:
    return [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
    ]


def configure_logging(level: str = "INFO", log_dir: Path | None = None) -> None:
    """Send structlog and standard-library logs (uvicorn included) to the console and, if given, a log folder.

    Safe to call more than once: it replaces the handlers it added before.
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
                    structlog.processors.dict_tracebacks,
                    structlog.processors.JSONRenderer(),
                ],
            )
        )
        handlers.append(file)

    for handler in handlers:
        setattr(handler, _HANDLER_TAG, True)
        root.addHandler(handler)
    root.setLevel(level)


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
