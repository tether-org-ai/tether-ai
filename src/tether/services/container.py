"""The services the API and the CLI share, built once (SDD 11.1).

Nothing outside this module and the lifespan decides how services are made: routers receive them through
dependencies and never open a database, load an adapter or scan a folder themselves.

SQLite connections belong to one thread, and the server answers requests on a pool of threads, so the container holds
no connection. `index()` opens a short-lived one for the caller; `new_scanner()` opens one for a background thread.
"""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field

from tether.adapters import registry as adapter_registry
from tether.adapters.registry import Registry
from tether.index import db as index_db
from tether.infra import history_db, presence
from tether.infra.datadir import DataDir
from tether.infra.settings import Settings
from tether.services import imports
from tether.services.batches import BatchService
from tether.services.events import EventBus
from tether.services.jobs import JobRunner
from tether.services.reader import SessionReader
from tether.services.scanner import Scanner
from tether.services.writes import WriteService


@dataclass
class Services:
    settings: Settings
    data: DataDir
    registry: Registry
    bus: EventBus = field(default_factory=EventBus)
    jobs: JobRunner = field(init=False)
    reader: SessionReader = field(init=False)
    writes: WriteService = field(init=False)
    batches: BatchService = field(init=False)

    def __post_init__(self) -> None:
        self.jobs = JobRunner(self.bus)
        self.reader = SessionReader(self.registry)
        self.writes = WriteService(self)
        self.batches = BatchService(self)

    @contextmanager
    def index(self) -> Iterator[sqlite3.Connection]:
        """A connection to index.db for the calling thread, closed when the block ends."""
        conn = index_db.connect(self.data.index_db)
        try:
            yield conn
        finally:
            conn.close()

    @contextmanager
    def history(self) -> Iterator[sqlite3.Connection]:
        """A connection to history.db (the journal, the admin and the sign-in sessions) for the calling thread."""
        conn = history_db.connect(self.data.history_db)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()

    def new_scanner(self) -> Scanner:
        """A scanner with its own index connection. The caller closes `scanner.conn`."""
        with self.history() as history:
            shared = imports.shared_map(history)
        return Scanner(
            index_db.open_index(self.data.index_db),
            self.registry,
            tool_output_max_chars=self.settings.index.tool_output_max_chars,
            shared=shared,
        )


def build_services(settings: Settings, registry: Registry | None = None) -> Services:
    """Make the data folder, make sure index.db exists with the current schema, and load the adapters. Raises
    `DataFolderInUse` when a server on another kernel runs on the folder."""
    data = DataDir(settings.home).ensure()
    presence.check(data.run)
    index_db.open_index(data.index_db).close()
    if registry is None:
        disabled = [name for name, entry in settings.adapters.items() if not entry.enabled]
        home = settings.agents_home if settings.agents_home_set else None
        registry = adapter_registry.load(disabled=disabled, home=home, extra=settings.extra_profiles())
    return Services(settings=settings, data=data, registry=registry)
