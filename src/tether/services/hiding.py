"""Hide the text the person who shares a session typed, wherever the package would carry it (SDD 9.5, FR-SHR-07).

Nothing is guessed: the person says what to hide, and is told how often it was found before the package is made. The
same walk counts and hides, so what was counted is what is hidden."""

import json
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import Any

from tether.domain.sharing import HIDDEN, TextCount

_CONVERSATION = frozenset({"blocks", "title"})
"""The fields of a session that hold what the viewer shows. The rest is the agent's own data behind it."""
_FREE = frozenset({"input", "data"})
"""The fields of a session whose names are not Tether.ai's: a tool's input and an agent's record. In them a name can be
anything, such as the path of a file."""
_FIELD_NAME = re.compile(r"[A-Za-z_]+")
"""A name of letters only is a field the agent looks for (`message`, `tool_use_id`). Renaming one breaks the record."""
_ENCODED = re.compile(r"(?:data:[\w/+.;=-]+,)?[A-Za-z0-9+/_=-]{200,}")
"""A picture, or a signature, written as text."""
_SHORT = 8
"""Shorter text turns up in a picture's letters by chance, and hiding it there would break the picture."""


def _is_kept(name: str, value: Any, kept: dict[str, Any]) -> bool:
    return isinstance(value, str) and name in kept and not kept[name]


def _forms(text: str) -> list[str]:
    """`text` as it was typed, and as JSON writes it once and twice: agents keep JSON in the texts of their JSON."""
    forms = [text]
    for _ in range(2):
        forms += [json.dumps(form, ensure_ascii=ascii_only)[1:-1] for form in forms for ascii_only in (False, True)]
    return list(dict.fromkeys(forms))


def _merged(spans: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """The spans in order, with those that overlap made one."""
    merged: list[tuple[int, int]] = []
    for start, end in sorted(spans):
        if merged and start < merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return merged


def _strings(value: Any) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for name, item in value.items():
            yield name
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


@dataclass
class _Tally:
    forms: list[str]
    text: str
    conversation: int = 0
    records: int = 0
    left: int = 0

    def add(self, count: int, *, shown: bool) -> None:
        if shown:
            self.conversation += count
        else:
            self.records += count

    def spans(self, value: str) -> list[tuple[int, int]]:
        found: list[tuple[int, int]] = []
        for form in self.forms:
            at = value.find(form)
            while at >= 0:
                found.append((at, at + len(form)))
                at = value.find(form, at + 1)
        return _merged(found) if found else found


class TextHider:
    """Replaces every occurrence of the texts, and keeps count. One hider is used for all the parts of one package."""

    def __init__(self, texts: Iterable[str]) -> None:
        self._tallies = [_Tally(_forms(text) if text else [], text) for text in texts]

    @property
    def counts(self) -> list[TextCount]:
        """What was found so far, in the order the texts were given."""
        return [TextCount(conversation=t.conversation, records=t.records, left=t.left) for t in self._tallies]

    def hide(self, value: Any, kept: dict[str, Any]) -> Any:
        """`value` (a session, or a part of a package shaped like one) with the texts replaced. The `kept` fields stay
        as they are, whatever they hold, and so do the names of fields: each is counted as left."""
        return self._walk(value, kept, free=False, shown=False)

    def hide_text(self, value: str) -> str:
        """One text of the conversation, with the texts replaced and counted."""
        return self._text(value, shown=True)

    def missed(self, value: Any) -> bool:
        """Whether a text that nothing had to be left for is still somewhere in `value`. It looks again without any of
        the rules above, so a mistake in them stops a package and does not leak."""
        forms = [form for t in self._tallies if not t.left for form in t.forms]
        return any(form in text.replace(HIDDEN, "\0") for text in _strings(value) for form in forms if form)

    def _walk(self, value: Any, kept: dict[str, Any], *, free: bool, shown: bool) -> Any:
        if isinstance(value, str):
            return self._text(value, shown=shown)
        if isinstance(value, dict):
            out: dict[str, Any] = {}
            for name, item in value.items():
                written = self._name(name, free=free, shown=shown)
                while written in out:
                    written += "_"
                if _is_kept(name, item, kept):
                    self._leave(item)
                    out[written] = item
                else:
                    out[written] = self._walk(
                        item,
                        kept.get(name) or {},
                        free=free or name in _FREE,
                        shown=shown or (not free and name in _CONVERSATION),
                    )
            return out
        if isinstance(value, list):
            return [self._walk(item, kept, free=free, shown=shown) for item in value]
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return self._number(value, free=free, shown=shown)
        return value

    def _leave(self, value: str) -> None:
        for tally in self._tallies:
            tally.left += len(tally.spans(value))

    def _name(self, name: str, *, free: bool, shown: bool) -> str:
        if free and not _FIELD_NAME.fullmatch(name):
            return self._text(name, shown=shown)
        self._leave(name)
        return name

    def _number(self, value: float, *, free: bool, shown: bool) -> Any:
        written = json.dumps(value)
        for tally in self._tallies:
            if free and written == tally.text:
                tally.add(1, shown=shown)
                return HIDDEN
        self._leave(written)
        return value

    def _text(self, value: str, *, shown: bool) -> str:
        spans: list[tuple[int, int]] = []
        for tally in self._tallies:
            found = tally.spans(value)
            if not found:
                continue
            if len(tally.text) < _SHORT and _ENCODED.fullmatch(value):
                tally.left += len(found)
                continue
            tally.add(len(found), shown=shown)
            spans += found
        if not spans:
            return value
        parts: list[str] = []
        at = 0
        for start, end in _merged(spans):
            parts += [value[at:start], HIDDEN]
            at = end
        return "".join([*parts, value[at:]])
