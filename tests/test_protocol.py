"""Protocol adapter tests."""

from __future__ import annotations

import pytest

from babelradio.core.errors import BabelRadioError, ErrorCode
from babelradio.protocol import BinaryMessageAdapter, PassthroughAdapter


def test_passthrough_roundtrip() -> None:
    ad = PassthroughAdapter()
    frame = ad.encode(b"raw-bytes", sequence=3, timestamp_ns=100)
    assert frame.sequence == 3
    assert int(frame.timestamp_ns) == 100
    assert ad.decode(frame) == b"raw-bytes"


def test_passthrough_rejects_non_bytes() -> None:
    ad = PassthroughAdapter()
    with pytest.raises(BabelRadioError) as ei:
        ad.encode("not-bytes")  # type: ignore[arg-type]
    assert ei.value.code == ErrorCode.PROTOCOL_INVALID


def test_binary_message_roundtrip() -> None:
    ad = BinaryMessageAdapter()
    msg = {"type": 42, "body": b"payload-data"}
    frame = ad.encode(msg, sequence=9, timestamp_ns=5000)
    assert frame.sequence == 9
    decoded = ad.decode(frame)
    assert decoded["type"] == 42
    assert decoded["body"] == b"payload-data"
    assert decoded["sequence"] == 9
    assert decoded["timestamp_ns"] == 5000


def test_binary_rejects_bad_shape() -> None:
    ad = BinaryMessageAdapter()
    with pytest.raises(BabelRadioError) as ei:
        ad.encode({"type": 1})  # missing body
    assert ei.value.code == ErrorCode.PROTOCOL_INVALID


def test_binary_rejects_length_mismatch() -> None:
    ad = BinaryMessageAdapter()
    frame = ad.encode({"type": 1, "body": b"abc"})
    from babelradio.core.frame import Frame, FrameHeader
    from babelradio.core.types import TimestampNs

    bad_payload = frame.payload[:-1]
    bad = Frame(
        header=FrameHeader(
            sequence=0,
            timestamp_ns=TimestampNs(0),
            length=len(bad_payload),
        ),
        payload=bad_payload,
    )
    with pytest.raises(BabelRadioError) as ei:
        ad.decode(bad)
    assert ei.value.code == ErrorCode.PROTOCOL_INVALID


def test_adapter_names() -> None:
    assert PassthroughAdapter().name == "passthrough"
    assert BinaryMessageAdapter().name == "binary_message"


def test_binary_type_non_integer() -> None:
    ad = BinaryMessageAdapter()
    with pytest.raises(BabelRadioError) as ei:
        ad.encode({"type": "nope", "body": b"x"})
    assert ei.value.code == ErrorCode.PROTOCOL_INVALID


def test_binary_type_negative() -> None:
    ad = BinaryMessageAdapter()
    with pytest.raises(BabelRadioError) as ei:
        ad.encode({"type": -1, "body": b"x"})
    assert ei.value.code == ErrorCode.PROTOCOL_INVALID


def test_binary_type_out_of_range() -> None:
    ad = BinaryMessageAdapter()
    with pytest.raises(BabelRadioError) as ei:
        ad.encode({"type": 0x10000, "body": b"x"})
    assert ei.value.code == ErrorCode.PROTOCOL_INVALID


def test_passthrough_negative_sequence() -> None:
    ad = PassthroughAdapter()
    with pytest.raises(BabelRadioError) as ei:
        ad.encode(b"x", sequence=-1)
    assert ei.value.code == ErrorCode.PROTOCOL_INVALID


def test_passthrough_non_int_timestamp() -> None:
    ad = PassthroughAdapter()
    with pytest.raises(BabelRadioError) as ei:
        ad.encode(b"x", timestamp_ns="bad")  # type: ignore[arg-type]
    assert ei.value.code == ErrorCode.PROTOCOL_INVALID


def test_binary_bool_type_rejected() -> None:
    ad = BinaryMessageAdapter()
    with pytest.raises(BabelRadioError) as ei:
        ad.encode({"type": True, "body": b"x"})
    assert ei.value.code == ErrorCode.PROTOCOL_INVALID
