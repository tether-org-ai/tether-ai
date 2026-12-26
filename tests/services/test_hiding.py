"""Hiding the text the sharer typed, wherever a shared session has it (FR-SHR-07)."""

import json
import time
from typing import Any

import pytest

from tether.domain.sharing import HIDDEN
from tether.services.hiding import TextHider

SECRET = 'hunter2"é\\x'
"""It has a quote, a letter that is not ASCII and a backslash, so JSON writes it in another way than it was typed."""


def hide(value: Any, *texts: str, kept: dict[str, Any] | None = None) -> tuple[Any, list[tuple[int, int, int]]]:
    hider = TextHider(texts)
    hidden = hider.hide(value, kept or {})
    return hidden, [(c.conversation, c.records, c.left) for c in hider.counts]


def test_every_occurrence_is_hidden_and_counted_by_where_it_is() -> None:
    document = {
        "title": "about hunter22",
        "cwd": "/work/hunter22",
        "messages": [
            {
                "blocks": [{"text": "hunter22, and hunter22"}, {"input": {"command": ["echo", "hunter22"]}}],
                "native": {"data": {"message": {"content": "hunter22, and hunter22"}}},
            }
        ],
        "passthrough": [{"data": {"env": {"X": "hunter22"}}}],
    }

    hidden, counts = hide(document, "hunter22", "not there")

    assert "hunter22" not in json.dumps(hidden)
    assert hidden["messages"][0]["blocks"][0]["text"] == f"{HIDDEN}, and {HIDDEN}"
    assert counts == [(4, 4, 0), (0, 0, 0)]


def test_text_is_found_as_it_was_typed_capitals_included() -> None:
    assert hide({"title": "Hunter22 hunter22"}, "hunter22") == ({"title": f"Hunter22 {HIDDEN}"}, [(1, 0, 0)])


def test_text_that_json_wrote_in_another_way_is_hidden_too() -> None:
    """Codex keeps a tool's arguments as JSON in a text, and a session that prints a transcript has JSON in JSON."""
    once = json.dumps({"cmd": SECRET})
    document = {
        "passthrough": [{"data": {"a": once, "b": json.dumps(once), "c": json.dumps(SECRET, ensure_ascii=False)}}]
    }

    hidden, counts = hide(document, SECRET)

    data = hidden["passthrough"][0]["data"]
    assert json.loads(data["a"]) == json.loads(json.loads(data["b"])) == {"cmd": HIDDEN}
    assert json.loads(data["c"]) == HIDDEN
    assert counts == [(0, 3, 0)]


def test_texts_that_overlap_leave_nothing_of_either() -> None:
    assert hide({"title": "x abcdef y"}, "abcd", "cdef")[0] == {"title": f"x {HIDDEN} y"}
    assert hide({"title": "ababab"}, "abab") == ({"title": HIDDEN}, [(1, 0, 0)])
    assert hide({"title": "secret-long secret"}, "secret", "secret-long")[0] == {"title": f"{HIDDEN} {HIDDEN}"}


def test_the_marker_itself_is_never_hidden_again() -> None:
    assert hide({"title": "it is hidden by me"}, "hidden", "by me")[0] == {"title": f"it is {HIDDEN} {HIDDEN}"}


def test_a_name_that_holds_the_text_is_hidden_but_a_field_name_stays_and_is_counted() -> None:
    """Claude Code keeps its file backups by path: the path is a name in the record, not a value."""
    files = {"/w/acme/a.py": {"version": 1}, "/w/acme/b.py": {"version": 1}}
    document = {"passthrough": [{"data": {"trackedFileBackups": files, "acme": "x"}}]}

    hidden, counts = hide(document, "acme")

    assert hidden["passthrough"][0]["data"] == {
        "trackedFileBackups": {f"/w/{HIDDEN}/a.py": {"version": 1}, f"/w/{HIDDEN}/b.py": {"version": 1}},
        "acme": "x",
    }
    assert counts == [(0, 2, 1)]


def test_two_names_that_become_the_same_both_stay() -> None:
    document = {"passthrough": [{"data": {"k-1234": "a", "k-5678": "b"}}]}
    hidden, _ = hide(document, "1234", "5678")
    assert sorted(hidden["passthrough"][0]["data"].values()) == ["a", "b"]


def test_a_number_that_is_the_text_is_hidden_and_one_that_only_holds_it_is_counted() -> None:
    document = {"messages": [{"blocks": [{"input": {"pin": 482193, "size": 14821930, "ok": True}}]}]}
    hidden, counts = hide(document, "482193")
    assert hidden["messages"][0]["blocks"][0]["input"] == {"pin": HIDDEN, "size": 14821930, "ok": True}
    assert counts == [(1, 0, 1)]


def test_what_holds_the_session_together_stays_and_is_counted() -> None:
    kept: dict[str, Any] = {"messages": {"id": {}, "native": {"data": {"uuid": {}}}}}
    document = {"messages": [{"id": "abc-1", "blocks": [{"text": "abc-1"}], "native": {"data": {"uuid": "abc-1"}}}]}
    hidden, counts = hide(document, "abc-1", kept=kept)
    assert (hidden["messages"][0]["id"], hidden["messages"][0]["native"]["data"]["uuid"]) == ("abc-1", "abc-1")
    assert hidden["messages"][0]["blocks"][0]["text"] == HIDDEN
    assert counts == [(1, 0, 2)]


def test_a_few_letters_do_not_break_a_picture_but_a_long_key_in_one_line_is_hidden() -> None:
    picture = "iVBORw0KGgo" + "AbcdEfgh1234+/xY" * 40
    document = {"passthrough": [{"data": {"image": f"data:image/png;base64,{picture}", "key": picture}}]}
    assert hide(document, "gh12") == (document, [(0, 0, 80)])
    hidden, counts = hide(document, picture)
    assert picture not in json.dumps(hidden)
    assert counts == [(0, 2, 0)]


def test_what_is_left_after_hiding_is_told() -> None:
    hider = TextHider(["hunter22", "hidden"])
    hider.hide({"title": "x"}, {})
    assert hider.missed({"a": [{"b": "my hunter22"}]})
    assert hider.missed({"my hunter22": 1})
    assert not hider.missed({"a": f"my {HIDDEN}"}), "the marker holds the word `hidden`"


def test_many_texts_in_a_large_session_take_seconds_not_minutes() -> None:
    """5 MB and 100 texts. Hiding 9,750 guessed values in a session of this size took 75 seconds."""
    line = "a line of what a tool printed, with nothing to hide in it " * 20
    document = {"passthrough": [{"data": {"stdout": f"{line} key-{n % 100:04}"}} for n in range(4500)]}
    texts = [f"key-{n:04}" for n in range(100)]

    start = time.perf_counter()
    _, counts = hide(document, *texts)

    assert time.perf_counter() - start < 10
    assert counts == [(0, 45, 0)] * 100


@pytest.mark.parametrize("texts", [[], [""]])
def test_nothing_to_hide_changes_nothing(texts: list[str]) -> None:
    assert hide({"title": "x"}, *texts)[0] == {"title": "x"}
