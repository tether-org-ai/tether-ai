"""NFR-PERF-01: the first index of 10,000 sessions (about 2 GB) finishes in under 2 minutes, later ones in under 5 s.

Every agent has its share of them, in its own format. The file agents hold the bytes: their transcripts are written
here, with seeded random words. The others are copies of a fixture session under a new id. Run with `make bench`.

What a scan costs depends on how much of a transcript can be searched, and most of one is tool output, which the index
cuts at 4,000 characters. About a fifth of the text here can be searched. In the real sessions this was compared with
it was a twentieth, so this is the harder case.
"""

import json
import random
import shutil
import sqlite3
import tempfile
import time
import uuid
from collections.abc import Iterator
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from tether.cli.world import open_services, refresh_index

pytestmark = pytest.mark.benchmark

FIXTURES = Path(__file__).parents[1] / "fixtures" / "home"
CLAUDE, CODEX, OPENCODE, CURSOR, CURSOR_CLI, ANTIGRAVITY, ANTIGRAVITY_CLI = 5000, 3000, 500, 300, 600, 300, 300
"""How many sessions each agent has: 10,000 together."""
ROUNDS = 6
"""How often a session has a prompt, a tool call, its output and an answer."""
FIRST_LIMIT, LATER_LIMIT = 120.0, 5.0
T0 = datetime(2026, 1, 1, tzinfo=UTC)


def new_id(rng: random.Random) -> str:
    return str(uuid.UUID(int=rng.getrandbits(128), version=4))


class Words:
    """Seeded texts, made once: a session of `ROUNDS` rounds is about 200 KB of them."""

    def __init__(self, rng: random.Random) -> None:
        letters = "abcdefghijklmnopqrstuvwxyz"
        words = ["".join(rng.choice(letters) for _ in range(rng.randint(3, 9))) for _ in range(5000)]

        def some(count: int, length: int) -> list[str]:
            return [" ".join(rng.choices(words, k=length)) for _ in range(count)]

        self.prompts, self.answers, self.outputs = some(400, 150), some(400, 300), some(200, 4400)


def stamp(number: int, step: int = 0) -> str:
    return (T0 + timedelta(minutes=number, seconds=step)).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def write_lines(path: Path, records: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(record) + "\n" for record in records))


def claude(home: Path, rng: random.Random, words: Words) -> None:
    for number in range(CLAUDE):
        session, parent = new_id(rng), None
        records: list[dict[str, object]] = []
        for turn in range(ROUNDS):
            call = {"type": "tool_use", "id": f"toolu_{turn}", "name": "Bash", "input": {"command": "make test"}}
            output = {"type": "tool_result", "tool_use_id": f"toolu_{turn}", "content": rng.choice(words.outputs)}
            said: tuple[tuple[str, object], ...] = (
                ("user", rng.choice(words.prompts)),
                ("assistant", [call]),
                ("user", [output]),
                ("assistant", [{"type": "text", "text": rng.choice(words.answers)}]),
            )
            for role, content in said:
                record: dict[str, object] = {
                    "type": role,
                    "uuid": new_id(rng),
                    "parentUuid": parent,
                    "sessionId": session,
                    "cwd": f"/home/user/project-{number % 40}",
                    "timestamp": stamp(number, len(records)),
                    "message": {"role": role, "content": content},
                }
                parent = record["uuid"]
                records.append(record)
        write_lines(home / ".claude" / "projects" / f"-home-user-project-{number % 40}" / f"{session}.jsonl", records)


def codex(home: Path, rng: random.Random, words: Words) -> None:
    for number in range(CODEX):
        session = new_id(rng)
        cwd = f"/home/user/project-{number % 40}"
        meta = {"id": session, "session_id": session, "cwd": cwd, "timestamp": stamp(number), "cli_version": "0.180.0"}
        records: list[dict[str, object]] = [{"timestamp": stamp(number), "type": "session_meta", "payload": meta}]
        for turn in range(ROUNDS):
            prompt = {"type": "input_text", "text": rng.choice(words.prompts)}
            answer = {"type": "output_text", "text": rng.choice(words.answers)}
            call = {"name": "shell", "arguments": '{"command": "make test"}', "call_id": f"call_{turn}"}
            output = {"call_id": f"call_{turn}", "output": rng.choice(words.outputs)}
            for payload in (
                {"type": "message", "role": "user", "content": [prompt]},
                {"type": "function_call", **call},
                {"type": "function_call_output", **output},
                {"type": "message", "role": "assistant", "content": [answer]},
            ):
                records.append({"timestamp": stamp(number, len(records)), "type": "response_item", "payload": payload})
        day = T0 + timedelta(days=number % 300)
        name = f"rollout-{day:%Y-%m-%d}T10-00-00-{session}.jsonl"
        write_lines(home / ".codex" / "sessions" / f"{day:%Y}" / f"{day:%m}" / f"{day:%d}" / name, records)


def clone_rows(conn: sqlite3.Connection, table: str, where: str, value: str, replace: dict[str, str]) -> None:
    """Insert the rows again, with every text of `replace` exchanged in every text column."""
    cursor = conn.execute(f"SELECT * FROM {table} WHERE {where}", (value,))  # noqa: S608 - names written here
    names = [column[0] for column in cursor.description]
    rows = []
    for row in cursor.fetchall():
        made = []
        for cell in row:
            if isinstance(cell, str):
                for old, new in replace.items():
                    cell = cell.replace(old, new)
            elif isinstance(cell, bytes):
                for old, new in replace.items():
                    cell = cell.replace(old.encode(), new.encode())
            made.append(cell)
        rows.append(made)
    columns, marks = ", ".join(f'"{n}"' for n in names), ", ".join("?" * len(names))
    conn.executemany(f"INSERT INTO {table} ({columns}) VALUES ({marks})", rows)  # noqa: S608 - names written here


def opencode(home: Path) -> None:
    database = home / ".local" / "share" / "opencode" / "opencode.db"
    with closing(sqlite3.connect(database)) as conn, conn:
        template = "ses_16ae46d3bsgm1jp0p2hjwikuwa"
        messages = [r[0] for r in conn.execute("SELECT id FROM session_message WHERE session_id = ?", (template,))]
        for number in range(OPENCODE):
            session = f"ses_{number:026d}"
            replace = {template: session, **{m: f"{m}_{number}" for m in messages}}
            clone_rows(conn, "session_v2", "id = ?", template, replace)
            clone_rows(conn, "session_message", "session_id = ?", template, replace)
            clone_rows(conn, "session_part", "session_id = ?", template, replace)


def cursor(home: Path, rng: random.Random) -> None:
    database = home / ".config" / "Cursor" / "User" / "globalStorage" / "state.vscdb"
    with closing(sqlite3.connect(database)) as conn, conn:
        template = "c0000001-0000-4000-8000-000000000001"
        for _ in range(CURSOR):
            replace = {template: new_id(rng)}
            clone_rows(conn, "composerHeaders", "composerId = ?", template, replace)
            clone_rows(conn, "cursorDiskKV", "key LIKE ?", f"%{template}%", replace)


def cursor_cli(home: Path, rng: random.Random) -> None:
    sessions = home / ".grok" / "agent-host" / "sessions"
    template = sessions / "00000001-0000-4000-8000-000000000001"
    for _ in range(CURSOR_CLI):
        session = new_id(rng)
        shutil.copytree(template, sessions / session)
        meta = sessions / session / "meta.json"
        meta.write_text(meta.read_text().replace(template.name, session))


def antigravity(home: Path, rng: random.Random, app: str, template: str, count: int) -> None:
    data = home / ".gemini" / app
    with closing(sqlite3.connect(data / "conversation_summaries.db")) as conn, conn:
        for _ in range(count):
            session = new_id(rng)
            clone_rows(conn, "conversation_summaries", "conversation_id = ?", template, {template: session})
            conversation = data / "conversations" / f"{template}.db"
            if conversation.is_file():
                shutil.copy(conversation, data / "conversations" / f"{session}.db")
            if (data / "brain" / template).is_dir():
                shutil.copytree(data / "brain" / template, data / "brain" / session)


def fill(home: Path) -> None:
    rng = random.Random(7)  # noqa: S311 - a seeded corpus, not a secret
    for fixture in ("opencode/2.5.1", "cursor/3.35.11", "cursor-cli/2.0.21", "antigravity/2.39.0",
                    "antigravity-cli/1.5.30"):  # fmt: skip
        shutil.copytree(FIXTURES / fixture, home, dirs_exist_ok=True)
    words = Words(rng)
    claude(home, rng, words)
    codex(home, rng, words)
    opencode(home)
    cursor(home, rng)
    cursor_cli(home, rng)
    antigravity(home, rng, "antigravity", "a1000000-0000-4000-8000-000000000001", ANTIGRAVITY)
    antigravity(home, rng, "antigravity-cli", "c1000000-0000-4000-8000-000000000001", ANTIGRAVITY_CLI)


@pytest.fixture
def machine(isolated_home: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """A home with every agent's sessions, removed afterwards: pytest would keep its own folders for three runs."""
    with tempfile.TemporaryDirectory(prefix="tether-bench-") as folder:
        home = Path(folder)
        monkeypatch.setenv("HOME", folder)
        monkeypatch.setenv("TETHER_HOME", str(home / ".tether"))
        monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
        fill(home)
        yield home


def test_a_first_scan_with_every_agent_stays_within_two_minutes(machine: Path) -> None:
    size = sum(p.stat().st_size for p in machine.rglob("*") if p.is_file())
    services = open_services()

    started = time.perf_counter()
    report = refresh_index(services)
    first = time.perf_counter() - started
    with services.index() as conn:
        found = dict(conn.execute("SELECT agent, count(*) FROM sessions GROUP BY agent").fetchall())
        searchable = conn.execute("SELECT sum(length(text)) FROM messages_fts").fetchone()[0]
    started = time.perf_counter()
    refresh_index(services)
    later = time.perf_counter() - started

    print(f"\n{size / 1e9:.2f} GB, {sum(found.values())} sessions: first {first:.1f} s, later {later:.1f} s")
    print(f"per agent: {found}; {searchable / size:.0%} of the text can be searched")
    assert report.failures == []
    assert sum(found.values()) >= 10_000
    assert len(found) == 7, "every agent has sessions"
    assert first < FIRST_LIMIT
    assert later < LATER_LIMIT
