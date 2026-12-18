"""Surgical writers: only the part asked for changes (FR-MCP-07)."""

import json

import pytest

from tether.adapters.sdk.surgical import SurgeryError, json_remove, json_set, toml_set_table

CLAUDE = """{
  "numStartups": 12,
  "projects": {
    "/work/a": {
      "allowedTools": [],
      "mcpServers": {
        "keep": {"type": "stdio", "command": "x"}
      }
    }
  },
  "mcpServers": {
    "one": {
      "command": "npx",
      "args": ["-y", "one"]
    },
    "two": {
      "command": "two"
    }
  },
  "theme": "dark"
}
"""


def test_setting_an_existing_server_changes_only_its_span() -> None:
    out = json_set(CLAUDE, ["mcpServers", "two"], {"command": "2", "args": ["--x"]})

    assert out.replace('"command": "2",\n      "args": [\n        "--x"\n      ]', '"command": "two"') == CLAUDE
    assert json.loads(out)["mcpServers"]["two"] == {"command": "2", "args": ["--x"]}


def test_adding_a_server_keeps_every_other_byte_and_the_final_newline() -> None:
    out = json_set(CLAUDE, ["mcpServers", "three"], {"command": "3"})

    assert out.startswith(CLAUDE[: CLAUDE.index('    "two": {') + len('    "two": {\n      "command": "two"\n    }')])
    assert out.endswith('"theme": "dark"\n}\n')
    assert json.loads(out)["mcpServers"]["three"] == {"command": "3"}
    assert list(json.loads(out)["mcpServers"]) == ["one", "two", "three"]


def test_adding_where_the_parent_is_missing_creates_it() -> None:
    out = json_set('{\n  "a": 1\n}\n', ["mcpServers", "s"], {"command": "c"})

    assert json.loads(out) == {"a": 1, "mcpServers": {"s": {"command": "c"}}}
    assert out.startswith('{\n  "a": 1,\n  "mcpServers"')


def test_an_empty_object_gets_its_first_member() -> None:
    out = json_set('{\n  "mcpServers": {}\n}\n', ["mcpServers", "s"], {"command": "c"})

    assert json.loads(out) == {"mcpServers": {"s": {"command": "c"}}}
    assert out.endswith("}\n")


def test_a_compact_file_stays_compact() -> None:
    out = json_set('{"a":1,"mcpServers":{"x":{"command":"c"}}}', ["mcpServers", "y"], {"command": "d"})

    assert "\n" not in out
    assert json.loads(out)["mcpServers"]["y"] == {"command": "d"}


def test_removing_a_server_keeps_the_others() -> None:
    first = json_remove(CLAUDE, ["mcpServers", "one"])
    last = json_remove(CLAUDE, ["mcpServers", "two"])

    assert list(json.loads(first)["mcpServers"]) == ["two"]
    assert list(json.loads(last)["mcpServers"]) == ["one"]
    assert json.loads(first)["projects"] == json.loads(CLAUDE)["projects"]
    assert last.endswith('"theme": "dark"\n}\n')


def test_removing_the_only_server_leaves_an_empty_object() -> None:
    out = json_remove('{\n  "mcpServers": {\n    "s": {}\n  },\n  "z": 1\n}\n', ["mcpServers", "s"])

    assert json.loads(out) == {"mcpServers": {}, "z": 1}


def test_removing_what_is_not_there_changes_nothing() -> None:
    assert json_remove(CLAUDE, ["mcpServers", "nope"]) == CLAUDE
    assert json_remove(CLAUDE, ["nope", "x"]) == CLAUDE


def test_a_path_through_something_that_is_not_an_object_is_refused() -> None:
    with pytest.raises(SurgeryError):
        json_set('{"mcpServers": 3}', ["mcpServers", "s"], {})


def test_a_project_scoped_server_is_reached_by_a_path_with_a_slash() -> None:
    out = json_set(CLAUDE, ["projects", "/work/a", "mcpServers", "new"], {"command": "n"})

    data = json.loads(out)
    assert list(data["projects"]["/work/a"]["mcpServers"]) == ["keep", "new"]
    assert data["mcpServers"] == json.loads(CLAUDE)["mcpServers"]


def test_text_with_unicode_and_escapes_is_kept() -> None:
    text = '{\n  "name": "caf\\u00e9 \\"x\\"",\n  "mcpServers": {}\n}\n'

    out = json_set(text, ["mcpServers", "é"], {"command": "ü"})

    assert out.startswith('{\n  "name": "caf\\u00e9 \\"x\\"",')
    assert json.loads(out)["mcpServers"]["é"] == {"command": "ü"}


TOML = """# my codex config
model = "gpt-5"   # the default

[mcp_servers.one]
command = "npx"   # runs it
args = ["-y", "one"]

[projects."/work/a"]
trust_level = "trusted"
"""


def test_toml_adds_a_server_and_keeps_comments_and_other_tables() -> None:
    out = toml_set_table(TOML, "mcp_servers", "two", {"command": "two", "args": ["x"]})

    assert out.startswith(TOML.rstrip("\n").split("\n\n[projects")[0])
    assert "# my codex config" in out
    assert 'model = "gpt-5"   # the default' in out
    assert "# runs it" in out
    assert '[projects."/work/a"]' in out
    assert "[mcp_servers.two]" in out


def test_toml_changes_one_value_of_a_server_in_place() -> None:
    out = toml_set_table(TOML, "mcp_servers", "one", {"command": "npx", "args": ["-y", "one"], "enabled": False})

    assert "enabled = false" in out
    assert 'command = "npx"   # runs it' in out


def test_toml_removes_a_server_and_the_table_when_it_was_the_last() -> None:
    out = toml_set_table(TOML, "mcp_servers", "one", None)

    assert "mcp_servers" not in out
    assert "# my codex config" in out
    assert '[projects."/work/a"]' in out


def test_toml_without_a_file_creates_the_table() -> None:
    out = toml_set_table("", "mcp_servers", "s", {"command": "c", "env": {"K": "v"}})

    assert out.count("[mcp_servers.s]") == 1
    assert 'K = "v"' in out


def test_toml_removing_what_is_not_there_changes_nothing() -> None:
    assert toml_set_table(TOML, "mcp_servers", "nope", None) == TOML
