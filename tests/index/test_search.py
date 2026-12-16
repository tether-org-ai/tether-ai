from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from tether.domain.identity import AccountInfo, Profile, SessionRef
from tether.domain.session import SessionMeta, SessionSource
from tether.index.db import open_index
from tether.index.query import parse
from tether.index.repo import Repo
from tether.index.search import MARK_OFF, MARK_ON, Search, segments

T0 = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)


def profile(agent: str, pid: str, email: str | None = None, uuid: str | None = None) -> Profile:
    account = AccountInfo(account_uuid=uuid, email=email) if uuid or email else None
    return Profile(id=pid, agent=agent, kind="config-dir", root=Path("/r") / pid, account=account)


def session(agent: str, pid: str, native: str, title: str, cwd: str, days: int, uuid: str | None = None) -> SessionMeta:
    return SessionMeta(
        ref=SessionRef(agent=agent, profile_id=pid, native_id=native),
        title=title,
        cwd=Path(cwd),
        created_at=T0 + timedelta(days=days),
        updated_at=T0 + timedelta(days=days),
        message_count=2,
        size_bytes=10,
        account_uuid=uuid,
        sources=[SessionSource(role="transcript", path=Path("/x"))],
        fingerprint="f",
    )


@pytest.fixture
def repo(tmp_path: Path) -> Iterator[Repo]:
    conn = open_index(tmp_path / "index.db")
    r = Repo(conn)
    r.upsert_profile(profile("claude", "claude:a", "me@x.com", "u1"))
    r.upsert_profile(profile("codex", "codex:a", "other@y.org", "u2"))
    yield r
    conn.close()


def add(repo: Repo, meta: SessionMeta, *texts: str) -> SessionMeta:
    repo.upsert_session(meta)
    repo.replace_messages(
        meta.key, [(f"m{i}", "user" if i % 2 == 0 else "assistant", "t", t) for i, t in enumerate(texts)]
    )
    return meta


def keys(page: object) -> list[str]:
    return [r.session.ref.native_id for r in page.results]  # type: ignore[attr-defined]


def test_a_word_finds_the_sessions_that_contain_it(repo: Repo) -> None:
    add(repo, session("claude", "claude:a", "s1", "One", "/w/a", 1), "the refresh token expires too early")
    add(repo, session("claude", "claude:a", "s2", "Two", "/w/b", 2), "nothing relevant here")
    page = Search(repo.conn).run(parse("refresh"))
    assert keys(page) == ["s1"]
    assert page.total == 1
    hit = page.results[0].hits[0]
    assert (hit.message_id, hit.role) == ("m0", "user")
    assert any(seg.match and seg.text.lower() == "refresh" for seg in hit.snippet)


def test_words_must_all_match_and_phrases_must_be_adjacent(repo: Repo) -> None:
    add(repo, session("claude", "claude:a", "s1", "One", "/w", 1), "rate limit exceeded for token bucket")
    add(repo, session("claude", "claude:a", "s2", "Two", "/w", 2), "limit the rate of the token refresh")
    assert set(keys(Search(repo.conn).run(parse("rate limit")))) == {"s1", "s2"}
    assert keys(Search(repo.conn).run(parse('"rate limit"'))) == ["s1"]
    assert keys(Search(repo.conn).run(parse("bucket refresh"))) == []


def test_ranking_puts_the_stronger_match_first(repo: Repo) -> None:
    add(
        repo,
        session("claude", "claude:a", "weak", "W", "/w", 1),
        "a long message about many unrelated things " * 20 + "oauth",
    )
    add(repo, session("claude", "claude:a", "strong", "S", "/w", 2), "oauth oauth oauth")
    assert keys(Search(repo.conn).run(parse("oauth"))) == ["strong", "weak"]


def test_only_the_best_three_hits_of_a_session_are_kept(repo: Repo) -> None:
    add(repo, session("claude", "claude:a", "s1", "One", "/w", 1), *[f"needle number {i}" for i in range(8)])
    page = Search(repo.conn).run(parse("needle"))
    assert len(page.results) == 1
    assert len(page.results[0].hits) == 3


def test_a_session_says_how_many_of_its_messages_match_not_only_the_three_it_shows(repo: Repo) -> None:
    add(repo, session("claude", "claude:a", "s1", "One", "/w", 1), *[f"needle number {i}" for i in range(8)])
    add(repo, session("claude", "claude:a", "s2", "Two", "/w", 2), "one needle here", "and nothing else")
    page = Search(repo.conn).run(parse("needle"))
    by_key = {r.session.ref.native_id: r for r in page.results}
    assert [len(by_key["s1"].hits), by_key["s1"].matches] == [3, 8]
    assert [len(by_key["s2"].hits), by_key["s2"].matches] == [1, 1]
    assert page.matches == 9


def test_the_matches_in_all_cover_every_session_not_just_the_page_asked_for(repo: Repo) -> None:
    for number in range(3):
        add(repo, session("claude", "claude:a", f"s{number}", "T", "/w", number), "needle one", "needle two")
    first = Search(repo.conn).run(parse("needle"), limit=1)
    assert len(first.results) == 1
    assert first.total == 3
    assert first.matches == 6


def test_a_title_match_with_no_text_hit_counts_no_matches(repo: Repo) -> None:
    add(repo, session("claude", "claude:a", "s1", "Needle title", "/w", 1), "something else")
    page = Search(repo.conn).run(parse("needle"))
    assert [(r.title_match, r.matches) for r in page.results] == [(True, 0)]
    assert page.matches == 0


def test_facets_count_the_matches_by_agent_and_by_project(repo: Repo) -> None:
    add(repo, session("claude", "claude:a", "s1", "One", "/code/billing-api", 1), "needle a", "needle b", "needle c")
    add(repo, session("claude", "claude:a", "s2", "Two", "/code/gateway", 2), "needle d")
    add(repo, session("codex", "codex:a", "s3", "Three", "/code/billing-api", 3), "needle e", "needle f")
    page = Search(repo.conn).run(parse("needle"))
    assert [(f.value, f.count) for f in page.agents] == [("claude", 4), ("codex", 2)]
    assert [(f.value, f.count) for f in page.projects] == [("billing-api", 5), ("gateway", 1)]


def test_a_facet_ignores_its_own_filter_so_the_other_choices_stay_on_offer(repo: Repo) -> None:
    add(repo, session("claude", "claude:a", "s1", "One", "/code/billing-api", 1), "needle a", "needle b")
    add(repo, session("codex", "codex:a", "s2", "Two", "/code/gateway", 2), "needle c")
    only_codex = Search(repo.conn).run(parse("needle agent:codex"))
    assert keys(only_codex) == ["s2"]
    assert [(f.value, f.count) for f in only_codex.agents] == [("claude", 2), ("codex", 1)]
    assert [(f.value, f.count) for f in only_codex.projects] == [("gateway", 1)]
    only_gateway = Search(repo.conn).run(parse("needle project:gateway"))
    assert [(f.value, f.count) for f in only_gateway.projects] == [("billing-api", 2), ("gateway", 1)]
    assert [(f.value, f.count) for f in only_gateway.agents] == [("codex", 1)]


def test_a_session_with_no_text_match_counts_once_in_the_facets(repo: Repo) -> None:
    add(repo, session("claude", "claude:a", "s1", "Needle title", "/code/billing-api", 1), "something else")
    assert [(f.value, f.count) for f in Search(repo.conn).run(parse("needle")).agents] == [("claude", 1)]
    add(repo, session("codex", "codex:a", "s2", "Plain", "/code/gateway", 2), "x")
    by_filter = Search(repo.conn).run(parse("agent:claude agent:codex"))
    assert sorted((f.value, f.count) for f in by_filter.agents) == [("claude", 1), ("codex", 1)]


def test_the_sessions_found_past_the_hit_cap_are_listed_so_the_counts_agree(
    repo: Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("tether.index.search.MAX_TEXT_HITS", 2)
    for n in range(5):
        add(repo, session("claude", "claude:a", f"s{n}", f"T{n}", "/code/api", n), "needle once", "needle twice")
    page = Search(repo.conn).run(parse("needle"), limit=10)
    assert page.total == 5, "every session that matches is listed, not only the ones the best hits came from"
    assert len(page.results) == 5
    assert page.matches == 10
    assert sum(r.matches for r in page.results) == page.matches
    assert [(f.value, f.count) for f in page.agents] == [("claude", 10)]


def test_a_project_choice_counts_what_choosing_it_returns(repo: Repo) -> None:
    add(repo, session("claude", "claude:a", "s1", "One", "/code/api", 1), "needle a", "needle b")
    add(repo, session("claude", "claude:a", "s2", "Two", "/code/rapid", 2), "needle c")
    add(repo, session("claude", "claude:a", "s3", "Three", "/x/api-gateway", 3), "needle d")
    search = Search(repo.conn)
    counts = {f.value: f.count for f in search.run(parse("needle")).projects}
    for folder, count in counts.items():
        assert search.run(parse(f"needle project:{folder}")).matches == count, folder
    assert counts["api"] == 4


def _count_scans(repo: Repo, queries: list[str]) -> list[int]:
    """How many full counting scans each query ran (the grouped count over every matching message)."""
    seen: list[str] = []
    repo.conn.set_trace_callback(seen.append)
    scans = []
    try:
        for raw in queries:
            before = len([sql for sql in seen if "GROUP BY f.session_key" in sql])
            Search(repo.conn).run(parse(raw))
            scans.append(len([sql for sql in seen if "GROUP BY f.session_key" in sql]) - before)
    finally:
        repo.conn.set_trace_callback(None)
    return scans


def test_the_counting_scan_is_reused_while_the_words_and_the_index_stay_the_same(repo: Repo) -> None:
    add(repo, session("claude", "claude:a", "s1", "One", "/code/api", 1), "needle a")
    add(repo, session("codex", "codex:a", "s2", "Two", "/code/web", 2), "needle b", "needle c")
    # Narrowing, paging and the facets all search the same words: only the first needs the scan.
    assert _count_scans(repo, ["needle", "needle agent:codex", "needle project:web", "needle"]) == [1, 0, 0, 0]
    assert _count_scans(repo, ["other"]) == [1], "other words are scanned"
    add(repo, session("claude", "claude:a", "s3", "Three", "/code/api", 3), "needle d")
    after = Search(repo.conn).run(parse("needle"))
    assert after.matches == 4, "a change to the index is never answered from before it"


def test_filters_narrow_the_sessions(repo: Repo) -> None:
    add(repo, session("claude", "claude:a", "c1", "C", "/work/Billing-API", 10, "u1"), "deploy the service")
    add(repo, session("codex", "codex:a", "x1", "X", "/work/etl", 40, "u2"), "deploy the service")
    search = Search(repo.conn)
    assert set(keys(search.run(parse("deploy")))) == {"c1", "x1"}
    assert keys(search.run(parse("deploy agent:codex"))) == ["x1"]
    assert set(keys(search.run(parse("deploy agent:codex agent:claude")))) == {"c1", "x1"}
    assert keys(search.run(parse("deploy project:billing"))) == ["c1"], "project matches anywhere in the path, any case"
    assert keys(search.run(parse("deploy account:me@x.com"))) == ["c1"]
    assert keys(search.run(parse("deploy account:OTHER"))) == ["x1"]
    assert keys(search.run(parse("deploy after:2026-12-20"))) == ["x1"]
    assert keys(search.run(parse("deploy after:2027-02-01"))) == []


def test_a_percent_or_underscore_in_a_filter_is_literal(repo: Repo) -> None:
    add(repo, session("claude", "claude:a", "s1", "One", "/work/my_repo", 1), "hello world")
    add(repo, session("claude", "claude:a", "s2", "Two", "/work/myXrepo", 1), "hello world")
    assert keys(Search(repo.conn).run(parse("hello project:my_repo"))) == ["s1"]
    assert keys(Search(repo.conn).run(parse("hello project:%"))) == []


def test_an_account_filter_also_matches_a_desktop_account_that_lists_the_session(repo: Repo) -> None:
    repo.upsert_profile(profile("claude", "claude:desktop/u9/o", "desk@z.com", "u9"))
    meta = session("claude", "claude:a", "s1", "One", "/w", 1).model_copy(update={"listed_in": ["claude:desktop/u9/o"]})
    add(repo, meta, "hello shared")
    assert keys(Search(repo.conn).run(parse("hello account:desk@z.com"))) == ["s1"]


def test_filters_alone_list_sessions_newest_first_and_hidden_ones_never_show(repo: Repo) -> None:
    add(repo, session("claude", "claude:a", "old", "Old", "/w", 1), "x")
    add(repo, session("claude", "claude:a", "new", "New", "/w", 9), "x")
    gone = add(repo, session("claude", "claude:a", "gone", "Gone", "/w", 5), "x")
    repo.conn.execute("UPDATE sessions SET hidden = 1 WHERE key = ?", (gone.key,))
    page = Search(repo.conn).run(parse("agent:claude"))
    assert keys(page) == ["new", "old"]
    assert page.results[0].hits == []
    assert keys(Search(repo.conn).run(parse("x"))) == ["new", "old"]


def test_paging_and_the_total(repo: Repo) -> None:
    for i in range(7):
        add(repo, session("claude", "claude:a", f"s{i}", "T", "/w", i), "common word")
    search = Search(repo.conn)
    first = search.run(parse("common"), limit=3)
    rest = search.run(parse("common"), limit=3, offset=3)
    assert first.total == rest.total == 7
    assert len(first.results) == 3
    assert len(rest.results) == 3
    assert not set(keys(first)) & set(keys(rest))


def test_markup_in_messages_is_returned_as_data_not_html(repo: Repo) -> None:
    add(repo, session("claude", "claude:a", "s1", "One", "/w", 1), "<script>alert(1)</script> needle here")
    hit = Search(repo.conn).run(parse("needle")).results[0].hits[0]
    assert "".join(seg.text for seg in hit.snippet).count("<script>") == 1
    assert [seg.text for seg in hit.snippet if seg.match] == ["needle"]
    assert MARK_ON not in "".join(seg.text for seg in hit.snippet)


def test_segments_split_on_the_markers() -> None:
    out = segments(f"a {MARK_ON}b{MARK_OFF} c")
    assert [(s.text, s.match) for s in out] == [("a ", False), ("b", True), (" c", False)]
    assert segments("") == []


def test_hostile_input_returns_nothing_instead_of_failing(repo: Repo) -> None:
    add(repo, session("claude", "claude:a", "s1", "One", "/w", 1), "plain text")
    for raw in ['"', "AND OR", "NEAR(x y)", "a:b:c", "'; DROP TABLE sessions; --", "*"]:
        Search(repo.conn).run(parse(raw))
    assert repo.conn.execute("SELECT count(*) FROM sessions").fetchone()[0] == 1


def test_title_and_path_matches_go_above_stronger_text_hits(repo: Repo) -> None:
    add(repo, session("claude", "claude:a", "text", "Unrelated", "/w/x", 9), "billing billing billing billing")
    add(repo, session("claude", "claude:a", "titled", "Fix billing bug", "/w/y", 1), "nothing about it in the messages")
    add(repo, session("claude", "claude:a", "pathy", "Other", "/work/billing-api", 2), "also nothing here")
    page = Search(repo.conn).run(parse("billing"))
    assert keys(page) == ["pathy", "titled", "text"], "title and path matches first, newest first, then text hits"
    assert [r.title_match for r in page.results] == [True, True, False]
    assert page.results[0].hits == [], "a title-only match has no text hits"
    assert page.total == 3


def test_a_session_found_by_title_and_by_text_appears_once_with_its_hits(repo: Repo) -> None:
    add(repo, session("claude", "claude:a", "both", "Billing cleanup", "/w", 1), "we fixed billing today")
    add(repo, session("claude", "claude:a", "other", "Misc", "/w", 2), "billing too")
    page = Search(repo.conn).run(parse("billing"))
    assert keys(page) == ["both", "other"]
    assert page.results[0].title_match is True
    assert len(page.results[0].hits) == 1
    assert page.results[1].title_match is False


def test_title_matching_needs_every_term_and_respects_filters_and_literal_wildcards(repo: Repo) -> None:
    add(repo, session("claude", "claude:a", "s1", "Fix billing bug", "/w", 1), "zzz")
    add(repo, session("codex", "codex:a", "s2", "Fix billing bug", "/w", 2), "zzz")
    assert keys(Search(repo.conn).run(parse("billing bug"))) == ["s2", "s1"]
    assert keys(Search(repo.conn).run(parse("billing deploy"))) == []
    assert keys(Search(repo.conn).run(parse("billing agent:claude"))) == ["s1"]
    assert keys(Search(repo.conn).run(parse("b%g"))) == [], "a percent sign is not a wildcard"
    assert keys(Search(repo.conn).run(parse("b_g"))) == [], "an underscore is not a wildcard"
    assert keys(Search(repo.conn).run(parse('"billing bug"'))) == ["s2", "s1"]


def test_the_role_filter_keeps_only_the_messages_said_by_that_role(repo: Repo) -> None:
    add(
        repo,
        session("claude", "claude:a", "s1", "One", "/w/a", 1),
        "the refresh token is read too early",  # m0, said by the user
        "the token is read before the clock is frozen",  # m1, said by the agent
    )
    add(repo, session("claude", "claude:a", "s2", "Two", "/w/b", 2), "only the user said token here")
    both = Search(repo.conn).run(parse("token"))
    assert sorted(keys(both)) == ["s1", "s2"]
    first = next(r for r in both.results if r.session.ref.native_id == "s1")
    assert sorted(h.message_id for h in first.hits) == ["m0", "m1"]
    agent_only = Search(repo.conn).run(parse("token role:assistant"))
    assert keys(agent_only) == ["s1"]
    assert [(h.message_id, h.role) for h in agent_only.results[0].hits] == [("m1", "assistant")]
    user_only = Search(repo.conn).run(parse("token role:user"))
    assert sorted(keys(user_only)) == ["s1", "s2"]
    assert all(h.role == "user" for r in user_only.results for h in r.hits)
