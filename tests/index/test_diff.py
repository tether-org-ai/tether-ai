from datetime import UTC, datetime
from pathlib import Path

from tether.domain.identity import SessionRef
from tether.domain.session import SessionMeta, SessionSource
from tether.index.diff import plan

T0 = datetime(2026, 12, 1, tzinfo=UTC)


def meta(native_id: str, fingerprint: str = "f") -> SessionMeta:
    return SessionMeta(
        ref=SessionRef(agent="claude", profile_id="claude:~/.claude", native_id=native_id),
        created_at=T0,
        updated_at=T0,
        message_count=1,
        size_bytes=1,
        sources=[SessionSource(role="transcript", path=Path("/x"))],
        fingerprint=fingerprint,
    )


def test_every_session_is_new_on_an_empty_index() -> None:
    result = plan([meta("a"), meta("b")], {})
    assert [m.ref.native_id for m in result.new] == ["a", "b"]
    assert result.changed == result.unchanged == []
    assert result.gone == []


def test_equal_fingerprints_cost_nothing() -> None:
    a = meta("a")
    result = plan([a], {a.key: "f"})
    assert result.unchanged == [a]
    assert result.to_read == []


def test_a_different_fingerprint_is_changed_and_a_missing_session_is_gone() -> None:
    a, b = meta("a", "new"), meta("b")
    result = plan([a], {a.key: "old", b.key: "f"})
    assert result.changed == [a]
    assert result.gone == [b.key]
    assert result.to_read == [a]


def test_the_plan_is_complete_and_exclusive() -> None:
    items = [meta(str(i), "f" if i % 2 else "g") for i in range(10)]
    stored = {m.key: "f" for m in items[:7]} | {"orphan": "f"}
    result = plan(items, stored)
    total = len(result.new) + len(result.changed) + len(result.unchanged)
    assert total == len(items)
    assert {m.key for m in result.new} == {m.key for m in items[7:]}
    assert result.gone == ["orphan"]
