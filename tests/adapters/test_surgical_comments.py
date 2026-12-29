"""Changing a settings file that has comments and trailing commas (OpenCode): both stay where they were."""

import json

import pytest

from tether.adapters.sdk import jsonc
from tether.adapters.sdk.surgical import SurgeryError, json_get, json_remove, json_set

SERVERS = ["mcp", "servers"]
TEXT = """{
  // my settings
  "theme": "dark", /* not "light", */
  "mcp": {
    "servers": {
      // the docs
      "docs": {
        "type": "local", // runs here
        "command": ["npx", "docs"],
      },
      "tickets": { "type": "remote", "url": "https://t.example//mcp" } // the last one
      // "old": {}
    }
  },
}
"""


def data(text: str) -> dict[str, object]:
    found = json.loads(jsonc.plain(text))
    assert isinstance(found, dict)
    return found


def test_a_file_with_comments_is_refused_unless_they_are_allowed() -> None:
    with pytest.raises(ValueError, match=r"."):
        json_set(TEXT, [*SERVERS, "new"], {})


def test_a_server_is_added_after_the_last_one_and_its_comment() -> None:
    out = json_set(TEXT, [*SERVERS, "new"], {"type": "local"}, comments=True)

    assert out == TEXT.replace(
        '"https://t.example//mcp" } // the last one\n',
        '"https://t.example//mcp" }, // the last one\n      "new": {\n        "type": "local"\n      }\n',
    )
    assert json_get(out, [*SERVERS, "new"], comments=True) == {"type": "local"}


def test_after_a_trailing_comma_no_second_one_is_written() -> None:
    text = '{\n  "a": 1, // one\n}\n'

    assert json_set(text, ["b"], 2, comments=True) == '{\n  "a": 1, // one\n  "b": 2\n}\n'


def test_only_what_differs_in_a_server_is_changed() -> None:
    wanted = {"type": "local", "command": ["npx", "docs", "-v"], "disabled": True}

    out = json_set(TEXT, [*SERVERS, "docs"], wanted, comments=True)

    assert '"type": "local", // runs here\n' in out
    assert "// the docs\n" in out
    assert json_get(out, [*SERVERS, "docs"], comments=True) == wanted
    assert json_set(TEXT, [*SERVERS, "docs"], json_get(TEXT, [*SERVERS, "docs"], comments=True), comments=True) == TEXT


@pytest.mark.parametrize(
    ("name", "gone"),
    [
        (
            "docs",
            """      "docs": {
        "type": "local", // runs here
        "command": ["npx", "docs"],
      },
""",
        ),
        ("tickets", """      "tickets": { "type": "remote", "url": "https://t.example//mcp" } // the last one\n"""),
    ],
)
def test_a_server_goes_with_the_note_on_its_own_line_and_no_other(name: str, gone: str) -> None:
    out = json_remove(TEXT, [*SERVERS, name], comments=True)

    assert out.replace('},\n      // "old"', '}\n      // "old"') == TEXT.replace(gone, "").replace(
        '},\n      // "old"', '}\n      // "old"'
    )
    kept = data(TEXT)
    del kept["mcp"]["servers"][name]  # type: ignore[index]
    assert data(out) == kept


def test_the_only_one_goes_and_the_comments_around_it_stay() -> None:
    text = '{\n  // before\n  "a": 1, // its own\n  // after\n}\n'

    assert json_remove(text, ["a"], comments=True) == "{\n  // before\n  // after\n}\n"


def test_an_object_that_holds_only_a_comment_gets_its_first_member() -> None:
    out = json_set("{\n  // nothing yet\n}\n", ["mcp", "servers", "a"], {"x": 1}, comments=True)

    assert "// nothing yet" in out
    assert data(out) == {"mcp": {"servers": {"a": {"x": 1}}}}


@pytest.mark.parametrize(
    "text",
    [
        '{"a":1}',
        '{ "a": 1 }',
        '{"a":1,}',
        '{"a": 1 /* x */, "b": {"c": [1,2,],},}',
        '{\n\t"a": 1 /* two\n\tlines */,\n\t"b": 2\n}',
        '{"a": 1} // end',
        '// start\n{\r\n  "a": 1\r\n}\r\n',
    ],
)
def test_whatever_the_style_the_result_is_the_change_and_the_comments_are_all_there(text: str) -> None:
    notes = [n for n in ("/* x */", "/* two\n\tlines */", "// end", "// start") if n in text]
    was = data(text)

    added = json_set(text, ["z"], {"k": "v"}, comments=True)
    changed = json_set(text, ["a"], 5, comments=True)
    removed = json_remove(text, ["a"], comments=True)

    assert data(added) == {**was, "z": {"k": "v"}}
    assert data(changed) == {**was, "a": 5}
    assert data(removed) == {k: v for k, v in was.items() if k != "a"}
    assert all(n in added and n in changed for n in notes)


def test_a_path_through_something_else_is_refused() -> None:
    with pytest.raises(SurgeryError):
        json_set('{"mcp": 1 /* x */}', [*SERVERS, "a"], {}, comments=True)
