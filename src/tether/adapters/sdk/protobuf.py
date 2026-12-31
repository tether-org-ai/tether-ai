"""The protobuf wire format without a schema, for agents that keep sessions in protobuf (Cursor, Antigravity).

Nothing here knows what a field means. A reader takes the numbers it knows and passes over the others, so a field an
agent adds later changes nothing.
"""

from collections.abc import Callable, Iterable

VARINT, FIXED64, BYTES, FIXED32 = 0, 1, 2, 5

Value = int | bytes
Field = tuple[int, Value]
"""A field number with its value: an int for a varint, otherwise its bytes."""


class Fixed(bytes):
    """The 4 or 8 bytes of a number of fixed width, so that it is written back as one."""


def _varint(data: bytes, at: int) -> tuple[int, int]:
    result = shift = 0
    while True:
        if at >= len(data) or shift > 63:
            raise ValueError("not protobuf: a number does not end")
        byte = data[at]
        result |= (byte & 0x7F) << shift
        at, shift = at + 1, shift + 7
        if not byte & 0x80:
            return result, at


def fields(data: bytes) -> list[Field]:
    """The fields of one message in their order. Raises ValueError when `data` is not a protobuf message."""
    found: list[Field] = []
    at = 0
    while at < len(data):
        tag, at = _varint(data, at)
        number, wire = tag >> 3, tag & 7
        value: Value
        if number == 0:
            raise ValueError("not protobuf: field number 0")
        if wire == VARINT:
            value, at = _varint(data, at)
        else:
            if wire == BYTES:
                size, at = _varint(data, at)
            elif wire in (FIXED64, FIXED32):
                size = 8 if wire == FIXED64 else 4
            else:
                raise ValueError(f"not protobuf: wire type {wire}")
            if at + size > len(data):
                raise ValueError("not protobuf: a field runs past the end")
            part = data[at : at + size]
            value, at = part if wire == BYTES else Fixed(part), at + size
        found.append((number, value))
    return found


def repeated(message: Iterable[Field], number: int) -> list[Value]:
    return [value for found, value in message if found == number]


def first(message: Iterable[Field], number: int) -> Value | None:
    return next((value for found, value in message if found == number), None)


def blob(message: Iterable[Field], number: int) -> bytes:
    """The bytes of a field, empty when it is not there."""
    value = first(message, number)
    return value if isinstance(value, bytes) else b""


def whole(message: Iterable[Field], number: int) -> int | None:
    value = first(message, number)
    return value if isinstance(value, int) else None


def text(message: Iterable[Field], number: int) -> str:
    return blob(message, number).decode("utf-8", errors="replace")


def sub(message: Iterable[Field], number: int) -> list[Field]:
    """The message inside a field, empty when it is not there."""
    return fields(blob(message, number))


def _encoded(number: int) -> bytes:
    out = bytearray()
    while True:
        byte, number = number & 0x7F, number >> 7
        out.append(byte | (0x80 if number else 0))
        if not number:
            return bytes(out)


def encode(message: Iterable[Field]) -> bytes:
    """A message with these fields: ints as varints, bytes as length-delimited values."""
    out = bytearray()
    for number, value in message:
        if isinstance(value, int):
            out += _encoded(number << 3 | VARINT) + _encoded(value)
        elif isinstance(value, Fixed):
            out += _encoded(number << 3 | (FIXED64 if len(value) == 8 else FIXED32)) + value
        else:
            out += _encoded(number << 3 | BYTES) + _encoded(len(value)) + value
    return bytes(out)


def message(data: bytes) -> list[Field] | None:
    """The fields of bytes that are a message and nothing else. Text that only looks like one does not come out the
    same when it is written again."""
    try:
        found = fields(data)
    except ValueError:
        return None
    if not found or any(number > 2000 for number, _ in found) or encode(found) != data:
        return None
    return found


def replaced(message: Iterable[Field], number: int, value: Value) -> list[Field]:
    """The message with another value for this field, wherever it has it."""
    return [(found, value if found == number else old) for found, old in message]


def map_text(data: bytes, change: Callable[[str], str]) -> bytes:
    """A message with `change` made to every text in it, however deep. Bytes that are no text stay."""
    if (inside := message(data)) is not None:
        out = [(n, v if isinstance(v, (int, Fixed)) else map_text(v, change)) for n, v in inside]
        return data if out == inside else encode(out)
    try:
        text = data.decode()
    except UnicodeDecodeError:
        return data
    return change(text).encode()
