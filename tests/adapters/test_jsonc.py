import json
from pathlib import Path

import pytest

from tether.adapters.sdk import jsonc

TEXT = """{
  // a comment with a "quote" and a comma,
  "url": "https://x.example//a", /* two
  lines, } */
  "escaped": "a \\" // no comment",
  "list": [1, 2, /* last */ ],
  "nested": { "a": 1, },
}
"""


def test_comments_and_trailing_commas_are_blanked_in_place() -> None:
    bare = jsonc.plain(TEXT)

    assert json.loads(bare) == {
        "url": "https://x.example//a",
        "escaped": 'a " // no comment',
        "list": [1, 2],
        "nested": {"a": 1},
    }
    assert len(bare) == len(TEXT)
    assert [i for i, c in enumerate(bare) if c == "\n"] == [i for i, c in enumerate(TEXT) if c == "\n"]
    assert bare.index('"nested"') == TEXT.index('"nested"')


@pytest.mark.parametrize("text", ['{"a": [1, {"b": "c,}"}]}', "[]", "", '"', "{ // open", "/* open", '{"a": 1,, }'])
def test_any_text_keeps_its_length_and_strict_json_its_bytes(text: str) -> None:
    assert len(jsonc.plain(text)) == len(text)
    assert jsonc.plain('{"a": [1, {"b": "c,}"}]}') == '{"a": [1, {"b": "c,}"}]}'


def test_a_file_that_cannot_be_read_is_empty(tmp_path: Path) -> None:
    (tmp_path / "half.json").write_text('{"a": ', encoding="utf-8")
    (tmp_path / "list.json").write_text("[1]", encoding="utf-8")

    assert jsonc.load(tmp_path / "half.json") == jsonc.load(tmp_path / "list.json") == {}
    assert jsonc.load(tmp_path / "none.json") == {}
    (tmp_path / "auth.json").write_text('{"a": 1}', encoding="utf-8")
    assert jsonc.load(tmp_path / "auth.json") == {}, "a login file is never opened"
