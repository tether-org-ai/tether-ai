import json
import sqlite3
from contextlib import closing
from pathlib import Path

from tests.sqlite_helpers import query

from tether.devtools.scrub_sqlite import scrub_sqlite
from tether.devtools.scrub_text import TextScrubber

HOME = "/home/alice"
PRIVATE = "Refactor the billing service for Acme"
TOKEN = "zz-private-credential-value"


def make_source(path: Path) -> None:
    db = sqlite3.connect(path)
    db.executescript(
        """
        CREATE TABLE session (id TEXT PRIMARY KEY, title TEXT, directory TEXT, data TEXT, time_created INTEGER);
        CREATE TABLE credential (id TEXT, value TEXT);
        CREATE TABLE ItemTable (key TEXT UNIQUE ON CONFLICT REPLACE, value BLOB);
        CREATE TABLE blobs (k TEXT PRIMARY KEY, v BLOB) WITHOUT ROWID;
        CREATE VIRTUAL TABLE search USING fts5(body);
        """
    )
    data = json.dumps({"role": "user", "text": PRIVATE})
    db.execute(
        "INSERT INTO session VALUES (?, ?, ?, ?, ?)",
        ("ses_ABC123", PRIVATE, "/home/alice/code/acme", data, 1797000000000),
    )
    db.execute("INSERT INTO credential VALUES (?, ?)", ("anthropic", TOKEN))
    db.execute("INSERT INTO ItemTable VALUES (?, ?)", ("cursorAuth/accessToken", TOKEN))
    db.execute("INSERT INTO ItemTable VALUES (?, ?)", ("workbench.panel", '{"visible":true}'))
    db.execute("INSERT INTO blobs VALUES (?, ?)", ("p1", b"\x0a\x0b" + PRIVATE.encode() + b"\xff"))
    db.execute("INSERT INTO search VALUES (?)", (PRIVATE,))
    db.commit()
    db.close()


def test_scrubbed_copy_keeps_schema_and_drops_everything_private(tmp_path: Path) -> None:
    source, target = tmp_path / "src.db", tmp_path / "out.db"
    make_source(source)
    report = scrub_sqlite(source, target, TextScrubber(home=HOME, salt=b"test-salt"))

    raw = target.read_bytes()
    for secret in (PRIVATE.encode(), TOKEN.encode(), b"alice", b"acme"):
        assert secret not in raw

    db = sqlite3.connect(target)
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"session", "credential", "ItemTable", "blobs", "search"} <= tables
    sid, title, directory, data, created = db.execute("SELECT * FROM session").fetchone()
    assert sid.startswith("ses_")  # the prefix parsers rely on survives; the rest is replaced
    assert sid != "ses_ABC123"
    assert len(sid) == len("ses_ABC123")
    assert len(title) == len(PRIVATE)
    assert directory.startswith("/home/user/code/")
    assert json.loads(data)["role"] == "user"
    assert created == 1797000000000
    assert db.execute("SELECT COUNT(*) FROM credential").fetchone() == (0,)
    assert [r[0] for r in db.execute("SELECT key FROM ItemTable")] == ["workbench.panel"]
    db.close()
    assert report.emptied_tables == ["credential"]
    assert report.deleted_secret_keys == 1
    assert report.zeroed_blobs == {"blobs.v": 1}


def test_source_is_left_untouched(tmp_path: Path) -> None:
    source, target = tmp_path / "src.db", tmp_path / "out.db"
    make_source(source)
    before = source.read_bytes()
    scrub_sqlite(source, target, TextScrubber(home=HOME, salt=b"test-salt"))
    assert source.read_bytes() == before


def test_triggers_cannot_copy_original_values_back(tmp_path: Path) -> None:
    source, target = tmp_path / "src.db", tmp_path / "out.db"
    db = sqlite3.connect(source)
    db.executescript(
        """
        CREATE TABLE notes (id INTEGER PRIMARY KEY, body TEXT);
        CREATE TABLE audit (old_body TEXT);
        CREATE TRIGGER keep_old AFTER UPDATE ON notes BEGIN INSERT INTO audit VALUES (old.body); END;
        """
    )
    db.execute("INSERT INTO notes VALUES (1, ?)", (PRIVATE,))
    db.commit()
    db.close()
    scrub_sqlite(source, target, TextScrubber(home=HOME, salt=b"s"))
    assert PRIVATE.encode() not in target.read_bytes()
    assert query(target, "SELECT COUNT(*) FROM audit")[0] == (0,)


def test_analyze_statistics_and_lookalike_table_names_are_handled(tmp_path: Path) -> None:
    source, target = tmp_path / "src.db", tmp_path / "out.db"
    db = sqlite3.connect(source)
    db.execute("CREATE TABLE sessions (title TEXT)")  # not a sqlite_ internal table, even though 'sqlite_' LIKE matches
    db.execute("CREATE TABLE sqliteXnotes (title TEXT)")  # the unescaped LIKE pattern 'sqlite_%' would skip this
    db.execute("CREATE INDEX by_title ON sessions(title)")
    for i in range(200):
        db.execute("INSERT INTO sessions VALUES (?)", (f"{PRIVATE} {i % 5}",))
    db.execute("INSERT INTO sqliteXnotes VALUES (?)", (PRIVATE,))
    db.execute("ANALYZE")
    db.commit()
    db.close()
    scrub_sqlite(source, target, TextScrubber(home=HOME, salt=b"s"))
    raw = target.read_bytes()
    assert PRIVATE.encode() not in raw
    assert b"Acme" not in raw
    names = {r[0] for r in query(target, "SELECT name FROM sqlite_master WHERE type='table'")}
    assert not names & {"sqlite_stat1", "sqlite_stat4"}


def test_a_table_named_like_a_full_text_shadow_is_still_scrubbed(tmp_path: Path) -> None:
    source, target = tmp_path / "src.db", tmp_path / "out.db"
    db = sqlite3.connect(source)
    db.execute("CREATE VIRTUAL TABLE search USING fts5(body)")
    db.execute("CREATE TABLE search_data_export (body TEXT)")  # looks like a shadow table but is not one
    db.execute("INSERT INTO search_data_export VALUES (?)", (PRIVATE,))
    db.commit()
    db.close()
    scrub_sqlite(source, target, TextScrubber(home=HOME, salt=b"s"))
    assert PRIVATE.encode() not in target.read_bytes()


def test_key_names_are_scrubbed_and_secret_keys_deleted_in_any_key_column(tmp_path: Path) -> None:
    source, target = tmp_path / "src.db", tmp_path / "out.db"
    db = sqlite3.connect(source)
    db.execute("CREATE TABLE kv (k TEXT, v TEXT)")
    for key, value in [
        ("composerData:0d04ac5e-7f04-4c5f-a934-56ec978ecfe4", "{}"),
        ("workbench.panel.sidebar", "x"),
        ("secret://mcp/github", "tokenvalue"),
        ("history/alice-acme-project", "x"),
    ]:
        db.execute("INSERT INTO kv VALUES (?, ?)", (key, value))
    db.commit()
    db.close()
    scrub_sqlite(source, target, TextScrubber(home=HOME, salt=b"s"))
    keys = [r[0] for r in query(target, "SELECT k FROM kv")]
    assert not any("secret" in k for k in keys)
    assert "workbench.panel.sidebar" in keys
    assert any(k.startswith("composerData:") and "0d04ac5e" not in k for k in keys)
    assert not any("alice" in k for k in keys)


def test_unknown_words_in_key_names_are_scrubbed_but_vocabulary_words_stay(tmp_path: Path) -> None:
    source, target = tmp_path / "src.db", tmp_path / "out.db"
    db = sqlite3.connect(source)
    db.execute("CREATE TABLE ItemTable (key TEXT, value TEXT)")
    for key in ["workbench.panel.sidebar", "acme-billing.lastOpened", "projects/acme-billing", "/home/alice/code/x"]:
        db.execute("INSERT INTO ItemTable VALUES (?, ?)", (key, "v"))
    db.commit()
    db.close()
    scrub_sqlite(source, target, TextScrubber(home=HOME, salt=b"s"))
    keys = [r[0] for r in query(target, "SELECT key FROM ItemTable")]
    assert "workbench.panel.sidebar" in keys
    assert not any("acme" in k.lower() or "alice" in k.lower() or "billing" in k.lower() for k in keys)
    # a word the reviewer approved can be allowed explicitly
    out2 = tmp_path / "out2.db"
    scrub_sqlite(source, out2, TextScrubber(home=HOME, salt=b"s"), frozenset({"lastOpened"}))
    assert any(k.endswith(".lastOpened") for (k,) in query(out2, "SELECT key FROM ItemTable"))


def test_a_row_key_can_make_scrubbing_stricter_but_never_looser(tmp_path: Path) -> None:
    source, target = tmp_path / "src.db", tmp_path / "out.db"
    db = sqlite3.connect(source)
    db.execute("CREATE TABLE kv (k TEXT, type TEXT)")
    db.execute("INSERT INTO kv VALUES ('model', 'acme-internal-2')")  # a structural row key must not keep the value
    db.execute("INSERT INTO kv VALUES ('sessionToken', 'whatever')")  # secret-looking keys are deleted anyway
    db.commit()
    db.close()
    scrub_sqlite(source, target, TextScrubber(home=HOME, salt=b"s"))
    rows = query(target, "SELECT k, type FROM kv")
    assert rows
    assert all("acme" not in value for _key, value in rows)
    assert all(key != "sessionToken" for key, _value in rows)


def test_an_opencode_database_keeps_what_its_reader_looks_for(tmp_path: Path) -> None:
    """Session ids stay apart and still pair up in every table, migration names and tool names stay readable."""
    source, target = tmp_path / "opencode.db", tmp_path / "out.db"
    first, second = "ses_d3ceabd52ffeJz1UhUTcuB6CdC", "ses_d3cea5289ffe0ImRjtscaWPaJY"
    part = {"type": "tool", "id": "call_1798569308746_0", "name": "subagent", "state": {"status": "completed"}}
    with closing(sqlite3.connect(source)) as db:
        db.execute("CREATE TABLE migration (id text PRIMARY KEY)")
        db.execute("CREATE TABLE event_sequence (aggregate_id text PRIMARY KEY, seq integer)")
        db.execute("CREATE TABLE session_v2 (id text PRIMARY KEY, title text, idle_outcome text)")
        db.execute("CREATE TABLE session_part (session_id text, call_id text, data text)")
        db.executemany(
            "INSERT INTO migration VALUES (?)",
            [("20261209143635_add_env_secret",), ("20261116181958_automation-event_position",)],
        )
        db.executemany("INSERT INTO event_sequence VALUES (?, 4)", [(first,), (second,)])
        db.executemany("INSERT INTO session_v2 VALUES (?, 'A private title', 'succeeded')", [(first,), (second,)])
        db.execute("INSERT INTO session_part VALUES (?, ?, ?)", (first, "call_1798569308746_0", json.dumps(part)))
        db.commit()
    scrub_sqlite(source, target, TextScrubber(home="/home/alice", salt=b"fixed"))
    with closing(sqlite3.connect(target)) as db:
        ids = [r[0] for r in db.execute("SELECT id FROM session_v2 ORDER BY rowid")]
        assert len(set(ids)) == 2
        assert all(i.startswith("ses_") and len(i) == len(first) and i not in {first, second} for i in ids)
        assert [r[0] for r in db.execute("SELECT aggregate_id FROM event_sequence ORDER BY rowid")] == ids
        assert [r[0] for r in db.execute("SELECT id FROM migration ORDER BY id DESC")] == [
            "20261209143635_add_env_secret",
            "20261116181958_automation-event_position",
        ]
        assert db.execute("SELECT title, idle_outcome FROM session_v2").fetchone()[1] == "succeeded"
        assert "private" not in db.execute("SELECT title FROM session_v2").fetchone()[0]
        session, call, data = db.execute("SELECT * FROM session_part").fetchone()
        assert session == ids[0]
        assert json.loads(data)["id"] == call != "call_1798569308746_0"
        assert json.loads(data)["name"] == "subagent"
