"""Open Tether.ai's services for a command, with an index that is current (SDD 12).

The CLI works with or without a running server, so it cannot rely on the server's watcher to have kept the index
fresh. Before it reads, it runs the same incremental scan the server runs: only sessions whose files changed are read
again, so on an unchanged machine it costs one listing.
"""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

from tether.cli.output import EXIT_BLOCKED, fail, warn
from tether.index import db as index_db
from tether.infra import presence
from tether.infra.datadir import DataDir
from tether.infra.logs import configure_logging
from tether.infra.settings import Settings, load_settings
from tether.services.container import Services, build_services
from tether.services.scanner import ScanReport


def _console_level(configured: str) -> str:
    """A command shows warnings and errors on the terminal; the log file keeps whatever `[log] level` asks for. Only
    DEBUG, which someone asks for to see what a command does, reaches the terminal."""
    return "DEBUG" if configured.upper() == "DEBUG" else "WARNING"


def refuse_shared_folder(settings: Settings) -> None:
    """Leave with the reason when a server on another kernel runs on the data folder."""
    try:
        presence.check(DataDir(settings.home).run)
    except presence.DataFolderInUse as error:
        fail(str(error), EXIT_BLOCKED)


def open_services() -> Services:
    settings = load_settings()
    refuse_shared_folder(settings)
    services = build_services(settings)
    configure_logging(settings.log_level, services.data.logs, console_level=_console_level(settings.log_level))
    return services


def _scan(services: Services) -> ScanReport:
    scanner = services.new_scanner()
    try:
        return scanner.scan_all()
    finally:
        scanner.conn.close()


def refresh_index(services: Services) -> ScanReport:
    """Scan every agent now. A session or agent that cannot be read is reported on stderr and skipped. A damaged index
    is emptied and filled again."""
    try:
        report = _scan(services)
    except sqlite3.DatabaseError as error:
        path = services.data.index_db
        if not index_db.says_damaged(error) or not index_db.is_damaged(path):
            raise
        warn("The search index was damaged. Building it again.")
        index_db.empty(path)
        report = _scan(services)
    for failure in report.failures[:5]:
        warn(f"Warning: {failure.where}: {failure.error}")
    if len(report.failures) > 5:
        warn(f"Warning: and {len(report.failures) - 5} more items could not be read.")
    return report


@contextmanager
def world(*, scan: bool = True) -> Iterator[tuple[Services, sqlite3.Connection]]:
    """The services and a connection to the index. With `scan`, the index is brought up to date first."""
    services = open_services()
    if scan:
        refresh_index(services)
    with services.index() as conn:
        yield services, conn
