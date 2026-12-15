import sqlite3
from pathlib import Path

import pytest

from tether.adapters.sdk import frontmatter
from tether.adapters.sdk.guard import CredentialAccessError
from tether.adapters.sdk.jsonl import head_and_tail, read_jsonl
from tether.adapters.sdk.sqlite import TableNotAllowedError, open_readonly, table_names


def test_jsonl_yields_offsets_and_tolerates_a_half_written_last_line(tmp_path: Path) -> None:
    path = tmp_path / "t.jsonl"
    path.write_bytes(b'{"a":1}\n\n{"b":2}\nnot json\n[1,2]\n{"c":')
    records = list(read_jsonl(path))
    assert [r.data for r in records] == [{"a": 1}, {"b": 2}, None, None, None]
    assert records[0].offset == 0
    assert records[1].offset == len(b'{"a":1}\n\n')
    # resuming from an offset gives the same records
    assert [r.data for r in read_jsonl(path, records[1].offset)] == [{"b": 2}, None, None, None]


def test_head_and_tail_skips_the_middle_of_big_files(tmp_path: Path) -> None:
    path = tmp_path / "big.jsonl"
    path.write_text("".join(f'{{"n":{i},"pad":"{"x" * 100}"}}\n' for i in range(2000)))
    head, tail = head_and_tail(path, head=3, tail_bytes=1000)
    assert [r.data["n"] for r in head if r.data] == [0, 1, 2]
    assert tail
    assert tail[-1].data is not None
    assert tail[-1].data["n"] == 1999
    assert tail[0].data is not None
    assert tail[0].data["n"] > 1900  # did not parse from the start


def test_small_files_have_no_separate_tail(tmp_path: Path) -> None:
    path = tmp_path / "s.jsonl"
    path.write_text('{"n":1}\n{"n":2}\n')
    head, tail = head_and_tail(path)
    assert len(head) == 2
    assert tail == []


def test_readers_refuse_credential_files(tmp_path: Path) -> None:
    secret = tmp_path / "auth.json"
    secret.write_text("{}")
    with pytest.raises(CredentialAccessError):
        list(read_jsonl(secret))
    with pytest.raises(CredentialAccessError), open_readonly(secret, ["t"]):
        pass


def make_db(path: Path) -> None:
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE session (id TEXT, title TEXT)")
    db.execute("CREATE TABLE credential (id TEXT, value TEXT)")
    db.execute("INSERT INTO session VALUES ('s1', 'hello')")
    db.execute("INSERT INTO credential VALUES ('anthropic', 'secret-value')")
    db.commit()
    db.close()


def test_sqlite_is_read_only_and_limited_to_allowed_tables(tmp_path: Path) -> None:
    path = tmp_path / "opencode.db"
    make_db(path)
    with open_readonly(path, ["session"]) as conn:
        assert [tuple(r) for r in conn.execute("SELECT id, title FROM session")] == [("s1", "hello")]
        assert set(table_names(conn)) == {"session", "credential"}  # the names are visible, the contents are not
        with pytest.raises(sqlite3.DatabaseError):
            conn.execute("SELECT value FROM credential").fetchall()
        with pytest.raises(sqlite3.DatabaseError):
            conn.execute("SELECT * FROM session s JOIN credential c ON c.id = s.id").fetchall()
        with pytest.raises(sqlite3.DatabaseError):
            conn.execute("INSERT INTO session VALUES ('x', 'y')")
        with pytest.raises(sqlite3.DatabaseError):
            conn.execute("ATTACH DATABASE ':memory:' AS other")
    with open_readonly(path, ["session"]) as conn:
        assert conn.execute("SELECT COUNT(*) FROM session").fetchone()[0] == 1


def test_error_type_for_disallowed_tables_is_exported() -> None:
    assert issubclass(TableNotAllowedError, PermissionError)


def test_frontmatter_parses_skills() -> None:
    meta, body = frontmatter.parse("---\nname: review\ndescription: Review a diff\n---\n# Review\nSteps\n")
    assert meta == {"name": "review", "description": "Review a diff"}
    assert body == "# Review\nSteps\n"
    assert frontmatter.parse("# No front matter\n") == ({}, "# No front matter\n")
    assert frontmatter.parse("---\nname: [unclosed\n---\nbody")[0] == {}
    assert frontmatter.parse("---\nnever closed\n")[0] == {}
    assert frontmatter.parse("﻿---\nname: x\n---\nb")[0] == {"name": "x"}
