"""Which account a session shows: the Desktop account that lists it, else the one that ran it, else its profile's."""

import sqlite3
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from tether.domain.identity import AccountInfo, Profile, SessionRef
from tether.domain.session import SessionMeta, SessionSource
from tether.index.db import open_index
from tether.index.listing import facets, list_sessions
from tether.index.query import parse
from tether.index.repo import Repo

T0 = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
CLI = "claude:~/.claude"
DESK_IRIS = "claude:desktop/a-iris/o1"
DESK_OTHER = "claude:desktop/a-other/o2"


def profile(id_: str, kind: str, account: str, email: str | None = None, name: str | None = None) -> Profile:
    return Profile(
        id=id_,
        agent="claude",
        kind=kind,  # type: ignore[arg-type]
        root=Path("/home/u") / id_.replace(":", "_").replace("/", "_"),
        account=AccountInfo(account_uuid=account, org_uuid="o", email=email, display_name=name),
    )


def session(native_id: str, account: str, listed: list[str]) -> SessionMeta:
    return SessionMeta(
        ref=SessionRef(agent="claude", profile_id=CLI, native_id=native_id),
        title=native_id,
        cwd=Path("/work/app"),
        created_at=T0,
        updated_at=T0 + timedelta(hours=1),
        message_count=2,
        size_bytes=10,
        models=[],
        surfaces=["desktop"],
        account_uuid=account,
        archived=False,
        listed_in=sorted(listed),
        sources=[SessionSource(role="transcript", path=Path(f"/home/u/.claude/projects/-p/{native_id}.jsonl"))],
        fingerprint=native_id,
        live=False,
    )


@pytest.fixture
def conn(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    connection = open_index(tmp_path / "index.db")
    repo = Repo(connection)
    repo.upsert_profile(profile(CLI, "config-dir", "a-iris", "iris@example.com", name="Work"), now=T0)
    repo.upsert_profile(profile(DESK_IRIS, "desktop-account", "a-iris", "iris@example.com"), now=T0)
    repo.upsert_profile(profile(DESK_OTHER, "desktop-account", "a-other", name="School"), now=T0)
    for native_id, account, listed in [
        ("s1", "a-iris", [DESK_OTHER]),  # the other Desktop account lists it, whoever the file names
        ("s2", "a-other", []),  # run by the other account in the CLI: no Desktop folder lists it
        ("s3", "a-iris", []),  # nothing says otherwise: its own profile's account
        ("s4", "a-nobody", []),  # an owner no profile knows: its own profile's account
        ("s5", "a-other", [DESK_IRIS, DESK_OTHER]),  # two folders list it: the one that ran it wins
        ("s6", "a-iris", [DESK_IRIS, DESK_OTHER]),
        ("s7", "a-iris", [DESK_IRIS]),
    ]:
        repo.upsert_session(session(native_id, account, listed), now=T0)
    yield connection
    connection.close()


def shown(conn: sqlite3.Connection, query: str = "") -> dict[str, tuple[str | None, str | None]]:
    page = list_sessions(conn, parse(query))
    return {i.meta.ref.native_id: (i.account_email, i.account_name) for i in page.items}


IRIS = ("iris@example.com", "Work")
OTHER = (None, "School")


def test_a_session_shows_the_desktop_account_that_lists_it_before_anything_else(conn: sqlite3.Connection) -> None:
    assert shown(conn)["s1"] == OTHER


def test_a_session_in_no_desktop_folder_shows_the_account_that_ran_it(conn: sqlite3.Connection) -> None:
    assert shown(conn)["s2"] == OTHER


def test_a_session_nothing_else_places_shows_its_own_profiles_account(conn: sqlite3.Connection) -> None:
    result = shown(conn)
    assert result["s3"] == IRIS
    assert result["s4"] == IRIS


def test_when_two_desktop_accounts_list_a_session_the_one_that_ran_it_wins(conn: sqlite3.Connection) -> None:
    result = shown(conn)
    assert result["s5"] == OTHER
    assert result["s6"] == IRIS


def test_the_name_one_profile_of_an_account_knows_titles_its_other_profiles_too(conn: sqlite3.Connection) -> None:
    assert shown(conn)["s7"] == IRIS, (
        "the Desktop folder has no name of its own; the CLI profile of the same account has"
    )


def test_the_account_filter_matches_the_account_that_is_shown(conn: sqlite3.Connection) -> None:
    assert set(shown(conn, "account:school")) == {"s1", "s2", "s5"}
    assert set(shown(conn, "account:work")) == {"s3", "s4", "s6", "s7"}
    assert set(shown(conn, "account:iris@example.com")) == {"s3", "s4", "s6", "s7"}


def test_the_account_facet_counts_what_each_desktop_account_lists_and_the_rest_as_claude_code(
    conn: sqlite3.Connection,
) -> None:
    assert {f.value: (f.name, f.count) for f in facets(conn).accounts} == {
        DESK_IRIS: ("Work · iris@example.com", 3),  # s5, s6, s7
        DESK_OTHER: ("School", 3),  # s1, s5, s6
        CLI: ("Claude Code", 3),  # s2, s3, s4: no Desktop account lists them
    }


def test_the_filter_for_a_desktop_account_finds_exactly_the_sessions_it_lists(conn: sqlite3.Connection) -> None:
    assert set(shown(conn, f"account:{DESK_IRIS}")) == {"s5", "s6", "s7"}
    assert set(shown(conn, f"account:{DESK_OTHER}")) == {"s1", "s5", "s6"}
    assert set(shown(conn, f"account:{CLI}")) == {"s2", "s3", "s4"}


def test_a_second_claude_code_folder_is_named_by_its_path(conn: sqlite3.Connection) -> None:
    work = "claude:~/.claude-work"
    Repo(conn).upsert_profile(profile(work, "config-dir", "a-iris"), now=T0)
    meta = session("s10", "a-iris", [])
    Repo(conn).upsert_session(
        meta.model_copy(update={"ref": SessionRef(agent="claude", profile_id=work, native_id="s10")})
    )

    assert {f.value: f.name for f in facets(conn).accounts}[work] == "Claude Code · ~/.claude-work"
    assert set(shown(conn, f"account:{work}")) == {"s10"}


def test_an_account_with_no_name_on_file_is_numbered(conn: sqlite3.Connection) -> None:
    nameless = "77ab51ba-70a8-410f-a2c8-16c10b538c7d"
    repo = Repo(conn)
    repo.upsert_profile(profile(f"claude:desktop/{nameless}/o3", "desktop-account", nameless), now=T0)
    repo.upsert_session(session("s8", nameless, []), now=T0)

    (item,) = [i for i in list_sessions(conn, parse("")).items if i.meta.ref.native_id == "s8"]

    assert (item.account_email, item.account_name) == (None, "Account1")
    repo.upsert_session(session("s11", nameless, [f"claude:desktop/{nameless}/o3"]), now=T0)
    names = {f.value: f.name for f in facets(conn).accounts}
    assert names[f"claude:desktop/{nameless}/o3"] == "Account1"
    assert shown(conn)["s1"] == OTHER, "a named account keeps its own name"
    assert set(shown(conn, "account:account1")) == {"s8", "s11"}, "the number is something to filter by"


def test_the_account_filter_names_an_account_with_its_name_and_its_e_mail(conn: sqlite3.Connection) -> None:
    names = {f.value: f.name for f in facets(conn).accounts}

    assert names[DESK_IRIS] == "Work · iris@example.com"
    assert names[DESK_OTHER] == "School"


def test_a_folder_that_is_not_a_desktop_account_is_numbered_like_any_other(conn: sqlite3.Connection) -> None:
    nameless = "2de12aab-70a8-410f-a2c8-16c10b538c7d"
    repo = Repo(conn)
    repo.upsert_profile(profile("codex:~/.codex", "config-dir", nameless), now=T0)
    ref = SessionRef(agent="codex", profile_id="codex:~/.codex", native_id="s9")
    repo.upsert_session(session("s9", nameless, []).model_copy(update={"ref": ref}), now=T0)

    (item,) = [i for i in list_sessions(conn, parse("")).items if i.meta.ref.native_id == "s9"]

    assert item.account_name == "Account1"
    assert {f.value: f.name for f in facets(conn).accounts}["codex:~/.codex"] == "Account1"


def test_numbers_follow_the_accounts_when_one_goes(conn: sqlite3.Connection) -> None:
    repo = Repo(conn)
    repo.upsert_profile(profile("claude:desktop/aaa/o3", "desktop-account", "aaa"), now=T0)
    repo.upsert_profile(profile("claude:desktop/bbb/o3", "desktop-account", "bbb"), now=T0)

    def titles() -> dict[str, str]:
        return dict(conn.execute("SELECT id, title FROM profiles WHERE title LIKE 'Account%'"))

    assert titles() == {"claude:desktop/aaa/o3": "Account1", "claude:desktop/bbb/o3": "Account2"}

    repo.delete_profile("claude:desktop/aaa/o3")

    assert titles() == {"claude:desktop/bbb/o3": "Account1"}
