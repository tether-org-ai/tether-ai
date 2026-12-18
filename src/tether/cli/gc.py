"""`tether gc`: apply snapshot retention now (SDD 8.7, 12.1)."""

from datetime import UTC, datetime

import typer

from tether import __version__
from tether.engine.executor import WriteLock, WriteLockBusy
from tether.engine.journal import Journal
from tether.engine.retention import collect
from tether.engine.snapshot import SnapshotStore
from tether.infra import history_db
from tether.infra.datadir import DataDir
from tether.infra.settings import load_settings


def gc() -> None:
    """Delete snapshots past the retention limits (30 days or 2 GB by default). The history stays; their undo goes."""
    settings = load_settings()
    data = DataDir(settings.home)
    if not data.snapshots.is_dir():
        typer.echo("Nothing to clean: no snapshots yet.")
        return
    history_db.migrate(data.history_db, __version__)
    conn = history_db.connect(data.history_db)
    try:
        with WriteLock(data.run / "write.lock", wait_seconds=5):
            removed = collect(
                Journal(conn),
                SnapshotStore(data.snapshots),
                now=datetime.now(UTC),
                days=settings.safety.retention_days,
                gb=settings.safety.retention_gb,
            )
    except WriteLockBusy as busy:
        typer.secho(str(busy), fg=typer.colors.YELLOW, err=True)
        raise typer.Exit(1) from None
    finally:
        conn.close()
    if not removed:
        typer.echo("Nothing to clean: every snapshot is within the limits.")
        return
    total = sum(item.size for item in removed)
    typer.echo(f"Removed {len(removed)} snapshot{'s' if len(removed) != 1 else ''} ({total / 1024 / 1024:.1f} MB).")
