"""Edit and fork of a Cursor CLI conversation: new blobs, and a new root that lists them.

A conversation is kept twice (docs/formats/cursor.md): the messages the model gets next (root field 1) and the turns the
person sees (root field 8). A change is made in both. Blobs are named by their hash, so nothing is changed in place.
"""

import hashlib
import json
import uuid
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from tether.adapters.sdk import protobuf
from tether.adapters.sdk.cursor_blobs import as_message, hashes, parts, typed_text
from tether.adapters.sdk.forking import (
    PLACEHOLDER,
    UnknownSelection,
    erase,
    estimate_tokens,
    longest_first,
    words_of,
)
from tether.adapters.sdk.protobuf import Field
from tether.domain.paths import PathRewrite

_MESSAGES, _TURNS = 1, 8
_STAYS = frozenset({1, 8, 9, 10, 21, 22, 26, 27, 39, 46})
"""The root fields that hold nothing of what was said. The others may repeat it, so a fork that removes drops them."""
_CALL, _CALL_ID = 2, 57
_BEFORE = 10
"""A prompt's field for the conversation as it was when it was sent, which the CLI rewinds to."""


def put(blobs: dict[str, bytes], data: bytes) -> bytes:
    """Keep a blob and give its hash, as a root or a turn names it."""
    name = hashlib.sha256(data).digest()
    blobs[name.hex()] = data
    return name


def empty_prompt(uid: str) -> bytes:
    """A prompt with no text, for a turn of replies only: the CLI loads no session with a turn that has no prompt."""
    return protobuf.encode([(2, uid.encode()), (4, 1)])


def message_bytes(message: Mapping[str, Any]) -> bytes:
    return json.dumps(message, ensure_ascii=False, separators=(",", ":")).encode()


def _swapped(message: list[Field], number: int, changes: Mapping[bytes, bytes | None]) -> list[Field]:
    """`message` with these values of one field replaced, or left out where the new value is None."""
    out: list[Field] = []
    for found, value in message:
        if found == number and isinstance(value, bytes) and value in changes:
            new = changes[value]
            if new is None:
                continue
            value = new
        out.append((found, value))
    return out


def _replaced(message: list[Field], number: int, value: bytes) -> list[Field]:
    return [(found, value if found == number else old) for found, old in message]


@dataclass
class _Turn:
    name: str
    inner: list[Field]
    users: list[tuple[str, str, str]]
    """Each prompt as (blob, message id, what was typed)."""
    steps: list[str]
    reply: str
    """The message id of the reply."""


def _turns(top: list[Field], blobs: Mapping[str, bytes]) -> list[_Turn]:
    found: list[_Turn] = []
    for name in hashes(top, _TURNS):
        try:
            inner = protobuf.sub(protobuf.fields(blobs[name]), 1)
            users = []
            for user in hashes(inner, 1):
                said = protobuf.fields(blobs[user])
                users.append((user, protobuf.text(said, 2) or user, protobuf.text(said, 1)))
        except (KeyError, ValueError):
            continue
        found.append(_Turn(name, inner, users, hashes(inner, 2), protobuf.text(inner, 3) or name))
    return found


def _fields_of(blobs: Mapping[str, bytes], name: str) -> list[Field]:
    try:
        return protobuf.fields(blobs.get(name, b""))
    except ValueError:
        return []


def _call_of(step: list[Field]) -> tuple[str, list[Field]] | None:
    """The call id and the fields of a tool step, or None for another step."""
    for number, value in step:
        if number == _CALL and isinstance(value, bytes):
            call = protobuf.fields(value)
            return protobuf.text(call, _CALL_ID), call
    return None


def _listed(top: list[Field], blobs: Mapping[str, bytes]) -> list[tuple[str, dict[str, Any]]]:
    return [(n, m) for n in hashes(top, _MESSAGES) if (m := as_message(blobs.get(n))) is not None]


def _request(message: Mapping[str, Any]) -> str | None:
    """The request a prompt started, which its turn is named by."""
    options = message.get("providerOptions")
    cursor = options.get("cursor") if isinstance(options, dict) else None
    found = cursor.get("requestId") if isinstance(cursor, dict) else None
    return found if isinstance(found, str) else None


def edit(
    root: bytes, blobs: Mapping[str, bytes], message: str, text: str, block: int
) -> tuple[str, dict[str, bytes], str]:
    """The new root, the new blobs and the message's role, after one text of one message was replaced."""
    top = protobuf.fields(root)
    turns = _turns(top, blobs)
    new: dict[str, bytes] = {}
    for turn in turns:
        for name, own, typed in turn.users:
            if own != message:
                continue
            if block != 0 or not typed:
                raise ValueError(f"the message has {int(bool(typed))} text blocks, not {block + 1}")
            user = put(new, protobuf.encode(_replaced(protobuf.fields(blobs[name]), 1, text.encode())))
            later = sum(t == typed for after in turns[turns.index(turn) + 1 :] for _, _, t in after.users)
            inner = _swapped(turn.inner, 1, {bytes.fromhex(name): user})
            return _finish(top, blobs, new, turn, inner, "user", typed, text, later), new, "user"
        if turn.reply == message:
            return _edit_reply(top, blobs, new, turns, turn, text, block), new, "assistant"
    raise UnknownSelection([message])


def _said_steps(blobs: Mapping[str, bytes], turns: Iterable[_Turn]) -> list[tuple[_Turn, str, str]]:
    """Every text of every reply, as (turn, step blob, text), in order."""
    found = []
    for turn in turns:
        for name in turn.steps:
            for number, value in _fields_of(blobs, name):
                if number == 1 and isinstance(value, bytes) and (said := protobuf.text(protobuf.fields(value), 1)):
                    found.append((turn, name, said))
    return found


def _edit_reply(
    top: list[Field],
    blobs: Mapping[str, bytes],
    new: dict[str, bytes],
    turns: list[_Turn],
    turn: _Turn,
    text: str,
    block: int,
) -> str:
    everything = _said_steps(blobs, turns)
    mine = [index for index, (of, _, _) in enumerate(everything) if of is turn]
    if block >= len(mine):
        raise ValueError(f"the message has {len(mine)} text blocks, not {block + 1}")
    _, name, old = everything[mine[block]]
    later = sum(said == old for _, _, said in everything[mine[block] + 1 :])
    step = [
        (number, protobuf.encode(_replaced(protobuf.fields(value), 1, text.encode())))
        if number == 1 and isinstance(value, bytes) and protobuf.text(protobuf.fields(value), 1) == old
        else (number, value)
        for number, value in protobuf.fields(blobs[name])
    ]
    changed = put(new, protobuf.encode(step))
    inner = _swapped(turn.inner, 2, {bytes.fromhex(name): changed})
    return _finish(top, blobs, new, turn, inner, "assistant", old, text, later)


def _finish(
    top: list[Field],
    blobs: Mapping[str, bytes],
    new: dict[str, bytes],
    turn: _Turn,
    inner: list[Field],
    role: str,
    old: str,
    text: str,
    later: int,
) -> str:
    """Write the changed turn, change the same words in the model's messages, and give the new root's name. `later`:
    how many times the old words come again after these, which picks the same place among the messages: a compaction
    drops the first ones, never the last."""
    whole = protobuf.encode(_replaced(protobuf.fields(blobs[turn.name]), 1, protobuf.encode(inner)))
    top = _swapped(top, _TURNS, {bytes.fromhex(turn.name): put(new, whole)})
    places = []
    for name, message in _listed(top, blobs):
        if message["role"] != role:
            continue
        for index, part in enumerate(parts(message)):
            said = part.get("text")
            if part.get("type") != "text" or not isinstance(said, str):
                continue
            if (typed_text(said) if role == "user" else said) == old:
                places.append((name, message, index))
    if len(places) > later:
        name, message, index = places[-1 - later]
        content = parts(message)
        wrapped = str(content[index]["text"]).strip().startswith("<user_query>")
        content[index] = {**content[index], "text": f"<user_query>\n{text}\n</user_query>" if wrapped else text}
        top = _swapped(top, _MESSAGES, {bytes.fromhex(name): put(new, message_bytes({**message, "content": content}))})
    return put(new, protobuf.encode(top)).hex()


@dataclass
class _Copy:
    """Copies blobs into a new session under new ids, and with `rewrite` into another folder."""

    blobs: Mapping[str, bytes]
    names: Mapping[str, str]
    rewrite: PathRewrite | None
    new: dict[str, bytes] = field(default_factory=dict)

    def word(self, text: str) -> str:
        text = self.names.get(text, text)
        return text if self.rewrite is None else str(self.rewrite(text))

    def tree(self, value: Any) -> Any:
        if isinstance(value, str):
            return self.word(value)
        if isinstance(value, dict):
            return {k: self.tree(v) for k, v in value.items()}
        return [self.tree(v) for v in value] if isinstance(value, list) else value

    def value(self, data: bytes) -> bytes:
        """A field of a message: the hash of a blob, a message inside it, or text."""
        if len(data) == 32 and data.hex() in self.blobs:
            return self.blob(data.hex())
        if _message(data) is not None:
            return self.message(data)
        try:
            text = data.decode()
        except UnicodeDecodeError:
            return data
        return self.word(text).encode()

    def message(self, data: bytes) -> bytes:
        fields = _message(data)
        if fields is None:
            return data
        out = [(n, self.value(v) if isinstance(v, bytes) else v) for n, v in fields]
        return data if out == fields else protobuf.encode(out)

    def blob(self, name: str) -> bytes:
        """Copy the blob of this name, and everything it names. Gives its new hash."""
        data = self.blobs[name]
        said = as_message(data)
        if said is None:
            return put(self.new, self.message(data))
        moved = self.tree(said)
        return put(self.new, data if moved == said else message_bytes(moved))


def _message(data: bytes) -> list[Field] | None:
    """The fields of bytes that are a protobuf message and nothing else. Text that only looks like one does not come
    out the same when written again."""
    try:
        fields = protobuf.fields(data)
    except ValueError:
        return None
    if not fields or any(number > 2000 for number, _ in fields) or protobuf.encode(fields) != data:
        return None
    return fields


@dataclass(frozen=True)
class Forked:
    root: str
    blobs: dict[str, bytes]
    words: list[str]
    """Every text that was taken out, longest first."""
    removed_messages: int
    trimmed_outputs: int
    tokens_before: int
    tokens_after: int


def _shortened(message: dict[str, Any], trim: set[str]) -> tuple[dict[str, Any], set[str]]:
    """A message without what the trimmed calls gave back, and the words that went."""
    content = parts(message)
    hit = [p for p in content if p.get("type") == "tool-result" and p.get("toolCallId") in trim]
    if not hit:
        return message, set()
    kept = [
        {"type": "tool-result", "toolCallId": p["toolCallId"], "toolName": p.get("toolName"), "result": PLACEHOLDER}
        if p in hit
        else p
        for p in content
    ]
    bare = {k: v for k, v in message.items() if k != "providerOptions"}  # it may repeat the output
    gone = {w for p in hit for w in words_of(p.get("result"))}
    return {**bare, "content": kept}, gone


def _without_result(step: bytes, trim: set[str], words: set[str]) -> bytes:
    """A step without what its call gave back, when it is one to trim. A failed call stays marked as failed."""
    whole = protobuf.fields(step)
    found = _call_of(whole)
    if found is None or found[0] not in trim:
        return step
    _, call = found
    kept: list[Field] = []
    for number, value in call:
        if number < _CALL_ID and isinstance(value, bytes):  # the kind of tool: arguments and result
            inside = protobuf.fields(value)
            given = protobuf.sub(inside, 2)
            failed = protobuf.first(given, 2) is not None and protobuf.first(given, 1) is None
            words |= _leaves(protobuf.blob(inside, 2))
            inside = [(n, v) for n, v in inside if n != 2]
            if failed:
                inside.append((2, protobuf.encode([(2, protobuf.encode([(1, PLACEHOLDER.encode())]))])))
            value = protobuf.encode(inside)
        kept.append((number, value))
    return protobuf.encode([(n, protobuf.encode(kept) if n == _CALL else v) for n, v in whole])


def _leaves(data: bytes) -> set[str]:
    """Every text inside a protobuf message."""
    if (fields := _message(data)) is not None:
        return {w for _, v in fields if isinstance(v, bytes) for w in _leaves(v)}
    try:
        return words_of(data.decode())
    except UnicodeDecodeError:
        return set()


def fork(
    root: bytes,
    blobs: Mapping[str, bytes],
    session: tuple[str, str],
    remove: set[str],
    trim: set[str],
    rewrite: PathRewrite | None = None,
    new_id: Callable[[], str] = lambda: str(uuid.uuid4()),
) -> Forked:
    """The blobs and root of a second session: the same conversation under new message ids, minus what was removed.
    `session`: the old and the new session id."""
    top = protobuf.fields(root)
    turns = _turns(top, blobs)
    listed = _listed(top, blobs)
    steps = {name: _fields_of(blobs, name) for turn in turns for name in turn.steps}
    calls = {found[0] for step in steps.values() if (found := _call_of(step)) is not None}
    known = {own for turn in turns for _, own, _ in turn.users} | {t.reply for t in turns if t.steps}
    if unknown := sorted((remove - known) | (trim - calls)):
        raise UnknownSelection(unknown)

    prompts = {t.reply for t in turns if any(own in remove for _, own, _ in t.users)}
    replies = {t.reply for t in turns if t.reply in remove}
    gone: set[str] = set()
    cut: set[str] = set()
    kept: list[dict[str, Any]] = []
    listed_calls: set[str] = set()
    before = after = 0
    current: str | None = None
    for _name, message in listed:
        before += len(message_bytes(message))
        role, request = message["role"], _request(message)
        current = request or current
        if (role == "user" and request in prompts) or (role in ("assistant", "tool") and current in replies):
            gone |= words_of(message.get("content"))
            continue
        message, words = _shortened(message, trim)
        cut |= words
        listed_calls |= {str(p["toolCallId"]) for p in parts(message) if "toolCallId" in p}
        kept.append(message)

    turns_kept: list[tuple[_Turn, list[str], list[str]]] = []
    for turn in turns:
        users = [name for name, own, _ in turn.users if own not in remove]
        gone |= {w for _, own, typed in turn.users if own in remove for w in words_of(typed)}
        mine = turn.steps
        if turn.reply in remove:
            gone |= {w for name in mine for w in _leaves(blobs.get(name, b""))}
            mine = []
        if users or mine:
            turns_kept.append((turn, users, mine))
    removed_words = longest_first(gone)

    kept_calls = {f[0] for _, _, mine in turns_kept for n in mine if (f := _call_of(steps[n])) is not None}
    old = kept_calls - listed_calls  # from before a compaction: their messages are no longer listed
    unlisted: list[dict[str, Any]] = []
    if old:
        for data in blobs.values():
            said = as_message(data)
            if said is not None and any(p.get("toolCallId") in old for p in parts(said)):
                said, lost = _shortened(said, trim)
                cut |= lost
                unlisted.append(said)

    names = {session[0]: session[1]}
    for turn, users, _ in turns_kept:
        names[turn.reply] = new_id()
        names |= {own: new_id() for name, own, _ in turn.users if name in users}
    copy = _Copy(dict(blobs), names, rewrite)

    def add(message: dict[str, Any]) -> bytes:
        if gone and message["role"] == "user" and _request(message) is None:  # a summary may repeat what was removed
            message = erase(message, removed_words)
        return put(copy.new, message_bytes(copy.tree(message)))

    messages = [add(message) for message in kept]
    for message in unlisted:
        add(message)

    changed = bool(remove or trim)
    named: list[bytes] = []
    spare = dict(blobs)
    for turn, users, mine in turns_kept:
        shorter = {bytes.fromhex(n): put(spare, _without_result(blobs[n], trim, cut)) for n in mine if n in blobs}
        inner = _swapped(turn.inner, 2, shorter)
        if changed:  # what a prompt remembers of the conversation before it may hold what was removed
            bare = {
                bytes.fromhex(n): put(spare, protobuf.encode([f for f in protobuf.fields(blobs[n]) if f[0] != _BEFORE]))
                for n in users
            }
            inner = _swapped(inner, 1, bare)
            users = [name.hex() for name in bare.values()]
        inner = [(n, v) for n, v in inner if not (n == 1 and isinstance(v, bytes) and v.hex() not in users)]
        inner = [(n, v) for n, v in inner if not (n == 2 and turn.reply in remove)]
        if not users:
            inner.insert(0, (1, put(spare, empty_prompt(new_id()))))
        whole = _replaced(protobuf.fields(blobs[turn.name]), 1, protobuf.encode(inner))
        copy.blobs = spare
        named.append(put(copy.new, copy.message(protobuf.encode(whole))))
        after += sum(len(spare.get(n.hex(), b"")) for n in shorter.values())

    out: list[Field] = []
    for number, value in top:
        if number in (_MESSAGES, _TURNS) or (changed and number not in _STAYS):
            continue
        out.append((number, copy.value(value) if isinstance(value, bytes) else value))
    out = [*((_MESSAGES, m) for m in messages), *((_TURNS, t) for t in named), *out]
    after += sum(len(message_bytes(m)) for m in kept)
    before += sum(len(blobs.get(n, b"")) for turn in turns for n in turn.steps)
    return Forked(
        put(copy.new, protobuf.encode(out)).hex(),
        copy.new,
        longest_first({*gone, *cut}),
        len(remove),
        len(trim),
        estimate_tokens(before),
        estimate_tokens(after),
    )
