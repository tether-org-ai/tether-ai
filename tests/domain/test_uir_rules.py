from datetime import UTC, datetime, timedelta

import pytest

from tether.domain.uir import Block, TextBlock, ToolCallBlock, ToolResultBlock, UIRMessage, UIRSession, UIRSource
from tether.domain.uir_rules import UIRValidationError, active_path, broken_links, problems, validate

T0 = datetime(2026, 12, 14, 9, 0, tzinfo=UTC)


def msg(mid: str, parent: str | None, minute: int | None, *blocks: Block, role: str = "user") -> UIRMessage:
    return UIRMessage.model_validate(
        {
            "id": mid,
            "parent_id": parent,
            "role": role,
            "timestamp": T0 + timedelta(minutes=minute) if minute is not None else None,
            "blocks": list(blocks) or [TextBlock(text=mid)],
        }
    )


def session(*messages: UIRMessage) -> UIRSession:
    return UIRSession(
        id="k", source=UIRSource(agent="claude", native_id="n"), created_at=T0, updated_at=T0, messages=list(messages)
    )


def ids(messages: list[UIRMessage]) -> list[str]:
    return [m.id for m in messages]


def test_active_path_follows_the_newest_branch() -> None:
    # u1 -> a1 -> u2 (old branch) and a1 -> u2b (edited prompt, newer) -> a2b
    s = session(msg("u1", None, 0), msg("a1", "u1", 1), msg("u2", "a1", 2), msg("u2b", "a1", 5), msg("a2b", "u2b", 6))
    assert ids(active_path(s)) == ["u1", "a1", "u2b", "a2b"]


def test_without_timestamps_the_last_leaf_in_order_wins() -> None:
    s = session(msg("u1", None, None), msg("x", "u1", None), msg("y", "u1", None))
    assert ids(active_path(s)) == ["u1", "y"]


def test_missing_parent_and_loops_are_cut() -> None:
    assert ids(active_path(session(msg("a", "ghost", 0), msg("b", "a", 1)))) == ["a", "b"]
    assert len(active_path(session(msg("a", "b", 0), msg("b", "a", 1)))) <= 2
    assert active_path(session()) == []


def test_paired_calls_are_valid() -> None:
    s = session(
        msg("u1", None, 0),
        msg("a1", "u1", 1, ToolCallBlock(call_id="c1", name="Bash"), role="assistant"),
        msg("r1", "a1", 2, ToolResultBlock(call_id="c1", output="ok"), role="tool"),
    )
    validate(s)


def test_unpaired_calls_and_orphan_results_are_reported() -> None:
    s = session(
        msg("u1", None, 0),
        msg("a1", "u1", 1, ToolCallBlock(call_id="c1", name="Bash"), role="assistant"),
        msg("r1", "a1", 2, ToolResultBlock(call_id="zz", output="?"), role="tool"),
    )
    details = [p.detail for p in problems(s)]
    assert details == ["tool result zz has no earlier call", "tool call c1 has no result"]
    with pytest.raises(UIRValidationError, match="c1"):
        validate(s)


def test_duplicate_ids_are_reported() -> None:
    s = session(msg("u1", None, 0), msg("u1", None, 1))
    assert "duplicate message id" in [p.detail for p in problems(s)]


def test_links_that_do_not_hold_are_found() -> None:
    hidden = "[hidden by sharer]"
    call = ToolCallBlock(call_id=hidden, name="Bash")
    broken = {
        "duplicate message id": session(msg("u1", None, 0), msg("u1", "u1", 1)),
        "its parents lead back to it": session(msg("a", "c", 0), msg("b", "a", 1), msg("c", "b", 2), msg("d", "c", 3)),
        "an id was hidden": session(msg("u1", None, 0), msg(f"x-{hidden}", "u1", 1)),
    }
    for detail, damaged in broken.items():
        assert detail in [p.detail for p in broken_links(damaged)], detail
    assert broken_links(session(msg("a", hidden, 0)))
    assert broken_links(session(msg("a", None, 0, call, role="assistant")))


def test_an_interrupted_call_a_branch_and_a_missing_parent_are_not_broken_links() -> None:
    call = ToolCallBlock(call_id="c1", name="Bash")
    s = session(
        msg("u1", "ghost", 0),
        msg("old", "u1", 1),
        msg("u2", "u1", 2),
        msg("a1", "u2", 3, TextBlock(text="[hidden by sharer]"), call, role="assistant"),
    )
    assert broken_links(s) == []
    assert problems(s), "a call without a result is only a problem for a session that is written as calls"


def test_a_second_result_for_one_call_is_reported() -> None:
    s = session(
        msg("a1", None, 1, ToolCallBlock(call_id="c1", name="Read"), role="assistant"),
        msg("r1", "a1", 2, ToolResultBlock(call_id="c1", output="1"), role="tool"),
        msg("r2", "r1", 3, ToolResultBlock(call_id="c1", output="2"), role="tool"),
    )
    assert [p.detail for p in problems(s)] == ["tool call c1 has more than one result"]


def test_results_on_another_branch_do_not_count() -> None:
    s = session(
        msg("a1", None, 1, ToolCallBlock(call_id="c1", name="Read"), role="assistant"),
        msg("r-old", "a1", 2, ToolResultBlock(call_id="c1", output="old"), role="tool"),
        msg("u-new", "a1", 9),  # newer branch without the result
    )
    assert [p.detail for p in problems(s)] == ["tool call c1 has no result"]
