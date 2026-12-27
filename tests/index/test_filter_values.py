"""What the search box suggests while a filter is typed (SDD 7.4)."""

from pathlib import Path

import pytest

from tests.index.test_search import add, keys, repo, session
from tether.domain.identity import AccountInfo, Profile
from tether.index.filter_values import FilterValue, filter_values
from tether.index.query import parse
from tether.index.repo import Repo
from tether.index.search import Search

__all__ = ["repo"]


def written(key: str, value: str) -> str:
    """The filter as the search box writes it (`filterText` in web/src/lib/search.ts)."""
    return f'{key}:"{value}"' if any(ch.isspace() for ch in value) else f"{key}:{value}"


def found(repo: Repo, q: str) -> int:
    query = parse(q)
    assert query.problems == ()
    assert query.terms == (), f"{q!r} is read as a filter and nothing else"
    return Search(repo.conn).run(query).total


def named(pid: str, title: str, email: str | None = None) -> Profile:
    account = AccountInfo(account_uuid=pid, email=email, display_name=title)
    return Profile(id=pid, agent="claude", kind="config-dir", root=Path("/r") / pid, account=account)


FOLDERS = ["/w/billing-api", "/w/my repo", "/w/Élan", "/w/ÉTÉ 2026", "/w/مشروع", "/w/100%_done", "/w/a:b", "/w/api"]


def test_every_value_finds_the_number_of_sessions_shown_beside_it(repo: Repo) -> None:
    repo.upsert_profile(named("claude:b", "Élodie Work", None))
    repo.upsert_profile(named("claude:c", "Personal", "p%_1@x.com"))
    for i, folder in enumerate(FOLDERS):
        add(repo, session("claude", ["claude:a", "claude:b", "claude:c"][i % 3], f"s{i}", "T", folder, i))
    add(repo, session("codex", "codex:a", "c1", "T", "/w/api/server", 9))
    values = filter_values(repo.conn)
    assert len(values.projects) == len(FOLDERS) + 1
    assert len(values.accounts) == 4
    for key, offered in (("agent", values.agents), ("account", values.accounts), ("project", values.projects)):
        for value in offered:
            assert found(repo, written(key, value.value)) == value.count >= 1, (key, value)


def test_agents_come_with_their_sessions_the_biggest_first(repo: Repo) -> None:
    add(repo, session("codex", "codex:a", "c1", "T", "/w/a", 1))
    for i in range(2):
        add(repo, session("claude", "claude:a", f"s{i}", "T", "/w/a", i))
    assert filter_values(repo.conn).agents == [FilterValue("claude", 2), FilterValue("codex", 1)]


def test_archived_sessions_count_because_search_finds_them_and_hidden_ones_do_not(repo: Repo) -> None:
    add(repo, session("claude", "claude:a", "s1", "T", "/w/old", 1).model_copy(update={"archived": True}))
    gone = add(repo, session("claude", "claude:a", "s2", "T", "/w/gone", 2))
    repo.conn.execute("UPDATE sessions SET hidden = 1 WHERE key = ?", (gone.key,))
    values = filter_values(repo.conn)
    assert values.projects == [FilterValue("old", 1)]
    assert values.agents == [FilterValue("claude", 1)]


def test_an_account_is_written_by_its_email_and_shown_with_its_name(repo: Repo) -> None:
    repo.upsert_profile(named("claude:b", "Work", "work@x.com"))
    repo.upsert_profile(named("claude:c", "No Mail"))
    for i, pid in enumerate(["claude:b", "claude:b", "claude:c"]):
        add(repo, session("claude", pid, f"s{i}", "T", "/w/a", i))
    assert filter_values(repo.conn).accounts == [
        FilterValue("work@x.com", 2, "Work"),
        FilterValue("No Mail", 1),
    ]


def test_places_that_share_an_account_are_one_suggestion_never_an_internal_id(repo: Repo) -> None:
    repo.upsert_profile(named("claude:~/.claude", "Work", "work@x.com"))
    repo.upsert_profile(named("claude:desktop/1/2", "Work", "work@x.com"))
    add(repo, session("claude", "claude:~/.claude", "s1", "T", "/w/a", 1))
    add(repo, session("claude", "claude:desktop/1/2", "s2", "T", "/w/a", 2))
    assert filter_values(repo.conn).accounts == [FilterValue("work@x.com", 2, "Work")]


def test_folders_that_differ_only_in_case_or_place_are_one_suggestion(repo: Repo) -> None:
    for i, folder in enumerate(["/w/Billing", "/w/Billing", "/other/billing"]):
        add(repo, session("claude", "claude:a", f"s{i}", "T", folder, i))
    assert filter_values(repo.conn).projects == [FilterValue("Billing", 3)]


def test_projects_are_ranked_by_the_sessions_in_the_folder_itself(repo: Repo) -> None:
    """`project:me` finds every session under /home/me, but the person's home is not the project they mean first."""
    add(repo, session("claude", "claude:a", "s0", "T", "/home/me", 0))
    for i in range(1, 4):
        add(repo, session("claude", "claude:a", f"s{i}", "T", "/home/me/billing", i))
    assert filter_values(repo.conn).projects == [FilterValue("billing", 3), FilterValue("me", 4)]


def test_a_value_the_search_box_cannot_write_is_left_out(repo: Repo) -> None:
    add(repo, session("claude", "claude:a", "s1", "T", '/w/the "old" one', 1))
    add(repo, session("claude", "claude:a", "s2", "T", "/", 2))
    assert filter_values(repo.conn).projects == []


def test_an_empty_index_has_nothing_to_suggest(repo: Repo) -> None:
    values = filter_values(repo.conn)
    assert (values.agents, values.accounts, values.projects) == ([], [], [])


@pytest.mark.parametrize("typed", ["Élan", "élan", "ÉLAN"])
@pytest.mark.parametrize("folder", ["Élan", "élan"])
def test_a_folder_with_an_accent_is_found_in_any_case(repo: Repo, folder: str, typed: str) -> None:
    add(repo, session("claude", "claude:a", "s1", f"About {folder}", f"/w/{folder}", 1))
    assert keys(Search(repo.conn).run(parse(f"project:{typed}"))) == ["s1"]
    assert keys(Search(repo.conn).run(parse(typed))) == ["s1"], "by the title and the folder too"
