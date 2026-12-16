"""Open Tether.ai's services for a command, with an index that is current (SDD 12).

The CLI works with or without a running server, so it cannot rely on the server's watcher to have kept the index
fresh. Before it reads, it runs the same incremental scan the server runs: only sessions whose files changed are read
again, so on an unchanged machine it costs one listing.
"""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

from tether.cli.output import warn
from tether.infra.logs import configure_logging
from tether.infra.settings import load_settings
from tether.services.container import Services, build_services
from tether.services.scanner import ScanReport


def _console_level(configured: str) -> str:
    """A command shows warnings and errors on the terminal; the log file keeps whatever `[log] level` asks for. Only
    DEBUG, which someone asks for to see what a command does, reaches the terminal."""
    return "DEBUG" if configured.upper() == "DEBUG" else "WARNING"


def open_services() -> Services:
    settings = load_settings()
    services = build_services(settings)
    configure_logging(settings.log_level, services.data.logs, console_level=_console_level(settings.log_level))
    return services


def refresh_index(services: Services) -> ScanReport:
    """Scan every agent now. A session or agent that cannot be read is reported on stderr and skipped."""
    scanner = services.new_scanner()
    try:
        report = scanner.scan_all()
    finally:
        scanner.conn.close()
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
