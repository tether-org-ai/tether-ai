"""Change one part of a config file and leave every other byte alone (FR-MCP-07).

JSON: the value at a path is found by scanning the text, and only that span is replaced, added or removed, so keys
elsewhere, their order, their spacing and a final newline stay as the agent wrote them.

TOML: `tomlkit` keeps comments, order and spacing; a table is changed through it.

Both check their own work: the result is parsed again and must equal the original with exactly that change made.
"""

import json
from dataclasses import dataclass
from typing import Any

import tomlkit
from tomlkit.items import Table

GAP = " \t\r\n"
_DECODER = json.JSONDecoder()


class SurgeryError(ValueError):
    """The file cannot be changed safely: it is not the shape expected, or the change did not come out as planned."""


@dataclass(frozen=True)
class _Member:
    key: str
    start: int  # where the key's quote is
    value_start: int
    end: int  # one past the value


def _skip(text: str, i: int) -> int:
    while i < len(text) and text[i] in GAP:
        i += 1
    return i


def _members(text: str, open_at: int) -> tuple[list[_Member], int]:
    """The members of the object whose `{` is at `open_at`, and where its `}` is."""
    if text[open_at : open_at + 1] != "{":
        raise SurgeryError("expected an object")
    found: list[_Member] = []
    i = _skip(text, open_at + 1)
    while text[i : i + 1] != "}":
        key, key_end = _DECODER.raw_decode(text, i)
        if not isinstance(key, str):
            raise SurgeryError("expected a key")
        colon = _skip(text, key_end)
        if text[colon : colon + 1] != ":":
            raise SurgeryError("expected a colon")
        value_start = _skip(text, colon + 1)
        _, end = _DECODER.raw_decode(text, value_start)
        found.append(_Member(key, i, value_start, end))
        i = _skip(text, end)
        if text[i : i + 1] == ",":
            i = _skip(text, i + 1)
        elif text[i : i + 1] != "}":
            raise SurgeryError("expected a comma")
    return found, i


def _line_indent(text: str, at: int) -> str:
    start = text.rfind("\n", 0, at) + 1
    line = text[start:at]
    return line if not line.strip() else ""


def _unit(text: str) -> str:
    """The indentation step the file uses: the leading space of its first indented line."""
    for line in text.splitlines()[1:]:
        stripped = line.lstrip(" \t")
        if stripped and stripped != line:
            return line[: len(line) - len(stripped)]
    return "  "


def _render(value: Any, indent: str, unit: str, multiline: bool) -> str:
    if not multiline:
        return json.dumps(value, ensure_ascii=False, separators=(", ", ": "))
    body = json.dumps(value, ensure_ascii=False, indent=unit)
    return body.replace("\n", "\n" + indent)


def _walk(text: str, path: list[str]) -> tuple[int | None, int | None, list[str]]:
    """How far down `path` the text goes: the `{` of the deepest object found, that object's position in `path`
    order, and the keys still missing. Returns (open_at, None, missing)."""
    open_at = _skip(text, 0)
    for depth, key in enumerate(path):
        members, _ = _members(text, open_at)
        member = next((m for m in members if m.key == key), None)
        if member is None:
            return open_at, None, path[depth:]
        if depth == len(path) - 1:
            return open_at, member.value_start, []
        if text[member.value_start : member.value_start + 1] != "{":
            raise SurgeryError(f"`{key}` is not an object")
        open_at = member.value_start
    return open_at, None, []


def _nested(missing: list[str], value: Any) -> Any:
    for key in reversed(missing[1:]):
        value = {key: value}
    return value


def json_get(text: str, path: list[str]) -> Any:
    data = json.loads(text)
    for key in path:
        if not isinstance(data, dict) or key not in data:
            return None
        data = data[key]
    return data


def _expected(text: str, path: list[str], value: Any, remove: bool) -> Any:
    data = json.loads(text)
    node = data
    for key in path[:-1]:
        node = node.setdefault(key, {}) if not remove else node.get(key, {})
    if remove:
        node.pop(path[-1], None)
    else:
        node[path[-1]] = value
    return data


def json_set(text: str, path: list[str], value: Any) -> str:
    """The text with the value at `path` set, creating the objects on the way. Nothing else changes."""
    if not path:
        raise SurgeryError("a path is needed")
    open_at, value_at, missing = _walk(text, path)
    assert open_at is not None  # noqa: S101 - the root is checked by _members
    unit = _unit(text)
    if value_at is not None:
        member = next(m for m in _members(text, open_at)[0] if m.key == path[-1])
        indent = _line_indent(text, member.start)
        multiline = "\n" in text[member.value_start : member.end] or bool(indent)
        out = text[: member.value_start] + _render(value, indent, unit, multiline) + text[member.end :]
    else:
        members, close = _members(text, open_at)
        child = _nested(missing, value)
        multiline = "\n" in text[open_at:close]
        if members:
            indent = _line_indent(text, members[0].start)
            at = members[-1].end
            item = f"{json.dumps(missing[0], ensure_ascii=False)}: {_render(child, indent, unit, multiline)}"
            out = (
                text[:at]
                + ","
                + (f"\n{indent}" if multiline and indent else " " if not multiline else "")
                + item
                + text[at:]
            )
        else:
            outer = _line_indent(text, open_at) or _line_indent(text, close)
            indent = outer + unit
            item = f"{json.dumps(missing[0], ensure_ascii=False)}: {_render(child, indent, unit, True)}"
            out = text[: open_at + 1] + f"\n{indent}{item}\n{outer}" + text[close:]
    if json.loads(out) != _expected(text, path, value, remove=False):
        raise SurgeryError("the change did not come out as planned; the file was left alone")
    return out


def _parent_open(text: str, path: list[str]) -> int:
    open_at = _skip(text, 0)
    for key in path:
        member = next(m for m in _members(text, open_at)[0] if m.key == key)
        open_at = member.value_start
    return open_at


def json_remove(text: str, path: list[str]) -> str:
    """The text without the key at `path`. A missing key is not an error: the text comes back unchanged."""
    if not path:
        raise SurgeryError("a path is needed")
    try:
        parent = _parent_open(text, path[:-1])
    except StopIteration:
        return text
    members, _ = _members(text, parent)
    index = next((i for i, m in enumerate(members) if m.key == path[-1]), None)
    if index is None:
        return text
    member = members[index]
    if len(members) == 1:
        close = _members(text, parent)[1]
        out = text[: parent + 1] + text[close:]
        out = (
            out[: parent + 1] + out[parent + 1 :].lstrip(GAP)
            if "\n" not in text[parent:close]
            else (text[: parent + 1] + "\n" + _line_indent(text, close) + text[close:])
        )
    elif index < len(members) - 1:
        out = text[: member.start] + text[members[index + 1].start :]
    else:
        out = text[: members[index - 1].end] + text[member.end :]
    if json.loads(out) != _expected(text, path, None, remove=True):
        raise SurgeryError("the change did not come out as planned; the file was left alone")
    return out


# --- TOML ----------------------------------------------------------------------------------------


def toml_set_table(text: str, table: str, name: str, values: dict[str, Any] | None) -> str:
    """The text with `[<table>.<name>]` set to `values` (keys not named are removed from it, keys of other tables and
    comments stay), or with it removed when `values` is None."""
    before = tomlkit.parse(text) if text.strip() else tomlkit.document()
    document = tomlkit.parse(text) if text.strip() else tomlkit.document()
    parent = document.get(table)
    if values is None:
        if isinstance(parent, Table) and name in parent:
            del parent[name]
            if not parent:
                del document[table]
    else:
        if not isinstance(parent, Table):
            parent = tomlkit.table(is_super_table=True)
            document[table] = parent
        current = parent.get(name)
        if isinstance(current, Table):
            for key in [k for k in current if k not in values]:
                del current[key]
            for key, value in values.items():
                if key not in current or _plain(current[key]) != value:
                    current[key] = _toml_value(value)
        else:
            created = tomlkit.table()
            for key, value in values.items():
                created[key] = _toml_value(value)
            parent[name] = created
    out = tomlkit.dumps(document)
    wanted = _plain(before)
    node = wanted.setdefault(table, {}) if values is not None else wanted.get(table, {})
    if values is None:
        node.pop(name, None)
        if not node:
            wanted.pop(table, None)
    else:
        node[name] = values
    if _plain(tomlkit.parse(out)) != wanted:
        raise SurgeryError("the change did not come out as planned; the file was left alone")
    return out


def _toml_value(value: Any) -> Any:
    if isinstance(value, dict):
        inline = tomlkit.inline_table()
        inline.update(value)
        return inline
    return value


def _plain(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_plain(v) for v in value]
    unwrapped = getattr(value, "unwrap", None)
    return unwrapped() if callable(unwrapped) else value
