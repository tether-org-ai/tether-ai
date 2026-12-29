from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from tether.domain.identity import SessionRef
from tether.domain.session import FileStamp, RowStamp, SessionMeta, SessionSource, fingerprint

NOW = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)


def meta(**overrides: object) -> SessionMeta:
    values: dict[str, object] = {
        "ref": SessionRef(agent="claude", profile_id="claude:~/.claude", native_id="abc"),
        "created_at": NOW,
        "updated_at": NOW,
        "message_count": 3,
        "size_bytes": 1200,
        "sources": [SessionSource(role="transcript", path=Path("/h/.claude/projects/p/abc.jsonl"))],
        "fingerprint": "f",
    }
    values.update(overrides)
    return SessionMeta.model_validate(values)


def test_fingerprint_ignores_order_and_tracks_changes() -> None:
    a = FileStamp(path=Path("/a"), size=1, mtime_ns=10)
    b = FileStamp(path=Path("/b"), size=2, mtime_ns=20)
    assert fingerprint([a, b]) == fingerprint([b, a])
    assert fingerprint([a, b]) != fingerprint([a, b.model_copy(update={"mtime_ns": 21})])
    assert fingerprint([a, b]) != fingerprint([a, b.model_copy(update={"size": 3})])


def test_a_session_in_a_database_is_stamped_by_its_own_row() -> None:
    row = RowStamp(path=Path("/agent.db"), row="s1", version="100:7")
    assert fingerprint([row]) == fingerprint([row.model_copy()])
    assert fingerprint([row]) != fingerprint([row.model_copy(update={"version": "101:7"})])
    assert fingerprint([row]) != fingerprint([row.model_copy(update={"row": "s2"})])
    file = FileStamp(path=Path("/meta.json"), size=1, mtime_ns=1)
    assert fingerprint([row, file]) == fingerprint([file, row])


def test_started_in_is_the_first_surface() -> None:
    assert meta(surfaces=["desktop", "cli"]).started_in == "desktop"
    assert meta().started_in == "unknown"


def test_key_comes_from_the_ref() -> None:
    session = meta()
    assert session.key == session.ref.key


def test_counts_cannot_be_negative() -> None:
    with pytest.raises(ValidationError):
        meta(message_count=-1)
