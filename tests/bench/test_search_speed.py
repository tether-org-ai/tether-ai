"""NFR-PERF-02: full-text search over 10,000 sessions returns in under 500 ms.

The corpus is synthetic and seeded, so runs are comparable: 10,000 sessions of 12 messages each, 60 words a message
from a vocabulary where a few words are very common and most are rare, like real prose. Run with `make bench`.
"""

import random
import statistics
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from tether.domain.identity import AccountInfo, Profile, SessionRef
from tether.domain.session import SessionMeta, SessionSource
from tether.index.db import open_index
from tether.index.query import parse
from tether.index.repo import Repo
from tether.index.search import Search

pytestmark = pytest.mark.benchmark

SESSIONS = 10_000
MESSAGES = 12
WORDS_PER_MESSAGE = 60
LIMIT_SECONDS = 0.5
T0 = datetime(2026, 1, 1, tzinfo=UTC)


def vocabulary(rng: random.Random) -> list[str]:
    letters = "abcdefghijklmnopqrstuvwxyz"
    return ["".join(rng.choice(letters) for _ in range(rng.randint(3, 9))) + str(i) for i in range(20_000)]


@pytest.fixture(scope="module")
def search(tmp_path_factory: pytest.TempPathFactory) -> Search:
    rng = random.Random(7)  # noqa: S311 - a seeded corpus, not a secret
    words = vocabulary(rng)
    weights = [1 / (rank + 1) for rank in range(len(words))]  # Zipf: a few words everywhere
    path: Path = tmp_path_factory.mktemp("bench") / "index.db"
    conn = open_index(path)
    repo = Repo(conn)
    agents = ["claude", "codex", "cursor", "opencode"]
    for agent in agents:
        repo.upsert_profile(
            Profile(
                id=f"{agent}:a",
                agent=agent,
                kind="config-dir",
                root=Path("/r"),
                account=AccountInfo(account_uuid=f"u-{agent}", email=f"{agent}@example.com"),
            )
        )
    conn.execute("BEGIN")
    started = time.perf_counter()
    for i in range(SESSIONS):
        agent = agents[i % len(agents)]
        meta = SessionMeta(
            ref=SessionRef(agent=agent, profile_id=f"{agent}:a", native_id=f"s{i}"),
            title=f"Session {i} about {words[rng.randrange(2000)]}",
            cwd=Path(f"/work/project-{i % 50}"),
            created_at=T0 + timedelta(minutes=i),
            updated_at=T0 + timedelta(minutes=i),
            message_count=MESSAGES,
            size_bytes=1000,
            sources=[SessionSource(role="transcript", path=Path("/x"))],
            fingerprint="f",
        )
        repo.upsert_session(meta)
        rows = [
            (
                f"m{m}",
                "user" if m % 2 == 0 else "assistant",
                "t",
                " ".join(rng.choices(words, weights, k=WORDS_PER_MESSAGE)),
            )
            for m in range(MESSAGES)
        ]
        repo.replace_messages(meta.key, rows)
    conn.execute("COMMIT")
    print(f"\nbuilt {SESSIONS} sessions, {SESSIONS * MESSAGES} messages in {time.perf_counter() - started:.1f}s")
    # The words used below: the most common, a mid-rank one, a rare one.
    pytest.words = (words[0], words[300], words[15_000], words[1], words[2])  # type: ignore[attr-defined]
    return Search(conn)


def timed(search: Search, raw: str) -> float:
    samples = []
    for _ in range(5):
        started = time.perf_counter()
        page = search.run(parse(raw), limit=50)
        samples.append(time.perf_counter() - started)
        assert page.total >= 0
    median = statistics.median(samples)
    print(f"  {median * 1000:6.1f} ms  (worst {max(samples) * 1000:6.1f} ms)  {raw}")
    return median


def test_search_stays_under_the_limit(search: Search) -> None:
    common, mid, rare, second, third = pytest.words  # type: ignore[attr-defined]
    queries = [
        common,
        mid,
        rare,
        f"{common} {second}",
        f'"{common} {second}"',
        f"{mid} {third} {rare}",
        f"{common} agent:codex",
        f"{common} project:project-7",
        f"{common} account:claude@example.com",
        f"{common} after:2026-03-01",
        f"{common} role:user",
        "session about",
        "agent:cursor",
    ]
    slow = {q: t for q in queries if (t := timed(search, q)) > LIMIT_SECONDS}
    assert not slow, f"over {LIMIT_SECONDS * 1000:.0f} ms: {slow}"
