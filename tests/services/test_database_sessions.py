"""Sessions that share one database: each one is read again only when its own rows changed (SDD 5.7)."""

import time
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest

from tests.adapters.fake_database import DatabaseAdapter, add_message, make_database
from tether.adapters.registry import LoadedAdapter, Registry
from tether.index import db as index_db
from tether.services.in_use import is_in_use
from tether.services.scanner import Scanner


@pytest.fixture
def adapter(tmp_path: Path) -> DatabaseAdapter:
    root = tmp_path / "agent"
    root.mkdir()
    make_database(root, sessions=3)
    return DatabaseAdapter(root)


@pytest.fixture
def scanner(adapter: DatabaseAdapter, tmp_path: Path) -> Iterator[Scanner]:
    registry = Registry(adapters={adapter.id: LoadedAdapter(adapter.id, adapter, set(adapter.capabilities))})
    found = Scanner(index_db.open_index(tmp_path / "index.db"), registry)
    yield found
    found.conn.close()


def test_a_message_in_one_session_reads_that_one_again_and_no_other(adapter: DatabaseAdapter, scanner: Scanner) -> None:
    first = scanner.scan_all()
    assert (first.new, first.failures) == (3, [])
    adapter.reads.clear()

    again = scanner.scan_all()
    assert (again.unchanged, adapter.reads) == (3, [])

    add_message(adapter.database, "ses-00000001", "one more")
    after = scanner.scan_all()

    assert (after.changed, after.unchanged) == (1, 2)
    assert adapter.reads == ["ses-00000001"]


def test_one_active_session_does_not_make_the_others_look_in_use(adapter: DatabaseAdapter) -> None:
    now = time.time()
    metas = list(adapter.list_sessions(adapter.detect()[0]))
    assert adapter.database.stat().st_mtime > now - 20, "the file itself was written a moment ago"
    metas[0] = metas[0].model_copy(update={"updated_at": datetime.fromtimestamp(now - 5, tz=UTC)})
    assert [is_in_use(meta, now) for meta in metas] == [True, False, False]
