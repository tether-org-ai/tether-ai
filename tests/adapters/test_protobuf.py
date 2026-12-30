"""The protobuf wire format without a schema: what is read is written back the same."""

import struct

from tether.adapters.sdk import protobuf


def test_every_kind_of_value_is_written_back_as_it_was() -> None:
    data = b"".join(
        (
            b"\x08\x96\x01",  # 1: the varint 150
            b"\x12\x03abc",  # 2: bytes
            b"\x1d" + struct.pack("<f", 0.5),  # 3: 32 bits
            b"\x21" + struct.pack("<d", 0.25),  # 4: 64 bits
        )
    )

    assert protobuf.encode(protobuf.fields(data)) == data
    assert protobuf.message(data) == protobuf.fields(data)


def test_a_change_of_the_text_reaches_every_level_and_nothing_else() -> None:
    signature = b"\x01\xff\xfe old"
    inner = protobuf.encode([(1, b"an old name"), (2, 7), (3, protobuf.Fixed(b"\0\0\0\0")), (4, signature)])
    data = protobuf.encode([(1, 14), (19, protobuf.encode([(2, inner)])), (5, b"kept")])

    changed = protobuf.map_text(data, lambda text: text.replace("an old", "a new"))

    found = protobuf.sub(protobuf.sub(protobuf.fields(changed), 19), 2)
    assert found == [(1, b"a new name"), (2, 7), (3, b"\0\0\0\0"), (4, signature)]
    assert protobuf.map_text(data, lambda text: text) is data
