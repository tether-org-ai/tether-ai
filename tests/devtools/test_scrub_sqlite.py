import json
import sqlite3
from pathlib import Path

from tether.devtools.scrub_sqlite import scrub_sqlite
from tether.devtools.scrub_text import TextScrubber

HOME = "/home/alice"
PRIVATE = "Refactor the billing service for Acme"
TOKEN = "zz-private-credential-value"  # noqa: S105 - fake value for the test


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
    assert report.emptied_tables == ["credential"]
    assert report.deleted_secret_keys == 1
    assert report.zeroed_blobs == {"blobs.v": 1}


def test_source_is_left_untouched(tmp_path: Path) -> None:
    source, target = tmp_path / "src.db", tmp_path / "out.db"
    make_source(source)
    before = source.read_bytes()
    scrub_sqlite(source, target, TextScrubber(home=HOME, salt=b"test-salt"))
    assert source.read_bytes() == before
