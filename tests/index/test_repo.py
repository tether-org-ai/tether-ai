import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from pydantic import SecretStr

from tether.domain.extensions import McpEntry, McpServer, Skill
from tether.domain.identity import AccountInfo, Profile, SessionRef
from tether.domain.session import SessionMeta, SessionSource
from tether.index.db import open_index
from tether.index.repo import Repo, iso, mask_spec, parse_iso

T0 = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
PROFILE = Profile(
    id="claude:~/.claude",
    agent="claude",
    kind="config-dir",
    root=Path("/home/u/.claude"),
    account=AccountInfo(account_uuid="a1", org_uuid="o1", email="u@example.com"),
)


def meta(native_id: str = "s1", **more: object) -> SessionMeta:
    fields: dict[str, object] = {
        "ref": SessionRef(agent="claude", profile_id=PROFILE.id, native_id=native_id),
        "title": "Fix the login",
        "cwd": Path("/work/app"),
        "created_at": T0,
        "updated_at": T0 + timedelta(hours=1),
        "message_count": 4,
        "size_bytes": 1234,
        "models": ["claude-sonnet-5-5"],
        "surfaces": ["desktop", "cli"],
        "account_uuid": "a1",
        "archived": True,
        "listed_in": ["claude:desktop/a1/o1"],
        "sources": [SessionSource(role="transcript", path=Path("/home/u/.claude/projects/-p/s1.jsonl"))],
        "fingerprint": "fp1",
        "live": False,
        **more,
    }
    return SessionMeta.model_validate(fields)


@pytest.fixture
def repo(tmp_path: Path) -> Iterator[Repo]:
    conn = open_index(tmp_path / "index.db")
    repo = Repo(conn)
    repo.upsert_profile(PROFILE, agent_version="2.1.339", now=T0)
    yield repo
    conn.close()


def test_times_are_fixed_width_so_text_order_is_time_order() -> None:
    early, late = datetime(2026, 1, 2, 3, 4, 5, 6, tzinfo=UTC), datetime(2026, 11, 12, 13, 14, 15, tzinfo=UTC)
    assert iso(early) < iso(late)
    assert len(iso(early)) == len(iso(late))
    assert parse_iso(iso(early)) == early


def test_a_session_round_trips_through_the_index(repo: Repo) -> None:
    original = meta()
    repo.upsert_session(original, est_tokens=900, now=T0)
    assert repo.get_session(original.key) == original
    row = repo.conn.execute("SELECT est_tokens, hidden FROM sessions WHERE key = ?", (original.key,)).fetchone()
    assert (row["est_tokens"], row["hidden"]) == (900, 0)


def test_upserting_again_updates_in_place(repo: Repo) -> None:
    repo.upsert_session(meta(), now=T0)
    repo.upsert_session(meta(title="Renamed", fingerprint="fp2", message_count=9), now=T0)
    assert repo.conn.execute("SELECT count(*) FROM sessions").fetchone()[0] == 1
    updated = repo.get_session(meta().key)
    assert updated is not None
    assert (updated.title, updated.fingerprint, updated.message_count) == ("Renamed", "fp2", 9)


def test_fingerprints_are_listed_per_profile_and_deleting_removes_text_too(repo: Repo) -> None:
    one, two = meta("s1"), meta("s2", fingerprint="fp2")
    for item in (one, two):
        repo.upsert_session(item)
        repo.replace_messages(item.key, [("m1", "user", "t", f"hello from {item.ref.native_id}")])
    assert repo.session_fingerprints(PROFILE.id) == {one.key: "fp1", two.key: "fp2"}
    assert repo.session_fingerprints("other") == {}
    repo.delete_sessions([one.key])
    assert repo.get_session(one.key) is None
    assert repo.conn.execute("SELECT count(*) FROM messages_fts").fetchone()[0] == 1


def test_replacing_a_sessions_text_drops_the_old_rows(repo: Repo) -> None:
    repo.upsert_session(meta())
    repo.replace_messages(meta().key, [("m1", "user", "t", "alpha"), ("m2", "assistant", "t", "beta")])
    repo.replace_messages(meta().key, [("m3", "user", "t", "gamma")])
    rows = [r["text"] for r in repo.conn.execute("SELECT text FROM messages_fts")]
    assert rows == ["gamma"]


def test_deleting_a_profile_removes_everything_that_belongs_to_it(repo: Repo) -> None:
    repo.upsert_session(meta())
    repo.replace_messages(meta().key, [("m1", "user", "t", "alpha")])
    repo.replace_skills(PROFILE.id, [skill()])
    repo.replace_mcp(PROFILE.id, [mcp_entry()])
    repo.delete_profile(PROFILE.id)
    for table in ("profiles", "sessions", "messages_fts", "skills", "mcp_entries"):
        assert repo.conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0  # noqa: S608 - fixed names


def skill(name: str = "review") -> Skill:
    return Skill(
        agent="claude",
        profile_id=PROFILE.id,
        scope="global",
        name=name,
        description="Review a diff",
        path=Path(f"/home/u/.claude/skills/{name}"),
        content_hash="h" * 64,
    )


def mcp_entry(name: str = "api") -> McpEntry:
    server = McpServer(
        name=name,
        transport="http",
        url="https://a.dev/mcp",
        headers={"Authorization": SecretStr("Bearer sk-live-abcdef0123456789")},
        env={"TOKEN": SecretStr("short")},
        extra={"timeout": 30, "apiKey": "also-secret-value"},
    )
    return McpEntry(
        agent="claude",
        profile_id=PROFILE.id,
        scope="user",
        source=Path("/home/u/.claude.json"),
        server=server,
        spec_hash="abc",
    )


def test_skills_are_replaced_per_profile(repo: Repo) -> None:
    repo.replace_skills(PROFILE.id, [skill("a"), skill("b")])
    repo.replace_skills(PROFILE.id, [skill("c")])
    assert [r["name"] for r in repo.conn.execute("SELECT name FROM skills")] == ["c"]


def test_mcp_entries_are_stored_masked_and_never_in_clear(repo: Repo) -> None:
    repo.replace_mcp(PROFILE.id, [mcp_entry()])
    row = repo.conn.execute("SELECT * FROM mcp_entries").fetchone()
    stored = json.dumps(dict(row))
    assert "sk-live-abcdef0123456789" not in stored
    assert "also-secret-value" not in stored
    spec = json.loads(row["spec_masked"])
    assert spec["headers"]["Authorization"].endswith("6789")
    assert spec["env"]["TOKEN"] == "••••"  # noqa: S105 - the mask; a short value shows no characters at all
    assert spec["extra_keys"] == ["apiKey", "timeout"]
    assert (row["transport"], row["enabled"], row["spec_hash"]) == ("http", 1, "abc")
    assert "Bearer" not in mask_spec(mcp_entry())


def test_meta_values_round_trip(repo: Repo) -> None:
    repo.set_meta("last_full_scan", "2026-12-01")
    assert repo.get_meta("last_full_scan") == "2026-12-01"
    assert repo.get_meta("missing") is None
    assert repo.profile_ids() == {PROFILE.id}


def test_the_live_flag_can_be_set_and_cleared(repo: Repo) -> None:
    repo.upsert_session(meta())
    repo.set_live([meta().key], True)
    assert repo.get_session(meta().key).live is True  # type: ignore[union-attr]
    repo.set_live([meta().key], False)
    assert repo.get_session(meta().key).live is False  # type: ignore[union-attr]
