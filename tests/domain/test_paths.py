"""Paths move from one project folder to another (FR-SES-13, SDD 9.4)."""

from datetime import UTC, datetime

import pytest

from tether.domain.paths import PathRewrite
from tether.domain.uir import RawRecord, TextBlock, UIRMessage, UIRSession, UIRSource

NOW = datetime(2026, 12, 18, tzinfo=UTC)


def test_paths_move_to_the_local_clone_without_touching_a_longer_name() -> None:
    record = RawRecord(format="claude-jsonl", data={"cwd": "/home/dana/api", "other": "/home/dana/api2/x"})
    session = UIRSession(
        id="k",
        source=UIRSource(agent="claude", native_id="n"),
        cwd="/home/dana/api",
        created_at=NOW,
        updated_at=NOW,
        messages=[
            UIRMessage(
                id="m",
                role="assistant",
                blocks=[TextBlock(text="edited /home/dana/api/src/x.py and /home/dana/api2/y.py, see ~/home/dana/api")],
                native=record,
            )
        ],
    )

    rewrite = PathRewrite("/home/dana/api", "/work/api")
    moved = rewrite.session(session)

    assert moved.cwd == "/work/api"
    block = moved.messages[0].blocks[0]
    assert isinstance(block, TextBlock)
    assert block.text == "edited /work/api/src/x.py and /home/dana/api2/y.py, see ~/home/dana/api"
    assert moved.messages[0].native is not None
    assert moved.messages[0].native.data == {"cwd": "/work/api", "other": "/home/dana/api2/x"}
    assert rewrite.mentions(session) == 1, "the agent's own copy of a path does not count, and neither does api2"
    assert rewrite.mentions(session, without={"m"}) == 0


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("/w/api", "/new"),
        ("/w/api/", "/new/"),
        ("cat '/w/api/a b.txt' /w/api2/x /w/api-old /w/api.bak", "cat '/new/a b.txt' /w/api2/x /w/api-old /w/api.bak"),
        ("file:///w/api/x.py", "file:///new/x.py"),
        ("/other/w/api", "/other/w/api"),
        ("nothing", "nothing"),
    ],
)
def test_only_whole_folder_names_are_replaced(text: str, expected: str) -> None:
    assert PathRewrite("/w/api/", "/new")(text) == expected


def test_a_folder_inside_the_old_one_is_not_replaced_twice() -> None:
    assert PathRewrite("/w/api", "/w/api/packages/one")("/w/api/x") == "/w/api/packages/one/x"


def test_signed_thinking_and_the_names_of_fields_stay() -> None:
    signed = {"type": "thinking", "thinking": "look in /w/api", "signature": "abc"}
    value = {"/w/api": [signed, {"type": "text", "text": "/w/api"}]}
    assert PathRewrite("/w/api", "/new")(value) == {"/w/api": [signed, {"type": "text", "text": "/new"}]}


def test_the_preview_says_how_many() -> None:
    rewrite = PathRewrite("/w/api", "/new")
    moved = "The working folder changes from /w/api to /new."
    assert rewrite.note(0) == f"{moved} No path in the conversation points into the old one."
    assert rewrite.note(1).startswith(f"{moved} 1 path in the conversation that points into the old one is ")
    assert rewrite.note(1234).endswith(" 1,234 paths in the conversation that point into the old one are rewritten.")
