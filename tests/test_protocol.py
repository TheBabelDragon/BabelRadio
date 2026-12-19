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


# --- Strict integer validation for BinaryMessageAdapter.type ---


@pytest.mark.parametrize(
    "bad_type",
    [
        3.7,
        True,
        False,
        "7",
        "42",
        None,
        1.0,
        object(),
    ],
)
def test_binary_type_rejects_non_int(bad_type: object) -> None:
    ad = BinaryMessageAdapter()
    with pytest.raises(BabelRadioError) as ei:
        ad.encode({"type": bad_type, "body": b"x"})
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


def test_binary_type_valid_u16_edges() -> None:
    ad = BinaryMessageAdapter()
    for t in (0, 1, 0xFFFF):
        frame = ad.encode({"type": t, "body": b"ok"})
        decoded = ad.decode(frame)
        assert decoded["type"] == t


# --- sequence / timestamp strict validation ---


@pytest.mark.parametrize(
    "kwargs",
    [
        {"sequence": True},
        {"sequence": False},
        {"sequence": 1.5},
        {"sequence": "3"},
        {"sequence": None},
        {"sequence": -1},
        {"timestamp_ns": True},
        {"timestamp_ns": 2.0},
        {"timestamp_ns": "100"},
        {"timestamp_ns": None},
        {"timestamp_ns": -5},
    ],
)
def test_passthrough_rejects_invalid_seq_ts(kwargs: dict) -> None:
    ad = PassthroughAdapter()
    with pytest.raises(BabelRadioError) as ei:
        ad.encode(b"x", **kwargs)  # type: ignore[arg-type]
    assert ei.value.code == ErrorCode.PROTOCOL_INVALID


@pytest.mark.parametrize(
    "kwargs",
    [
        {"sequence": True},
        {"sequence": 3.7},
        {"sequence": "7"},
        {"sequence": -1},
        {"timestamp_ns": False},
        {"timestamp_ns": 1.0},
        {"timestamp_ns": "0"},
        {"timestamp_ns": -1},
    ],
)
def test_binary_rejects_invalid_seq_ts(kwargs: dict) -> None:
    ad = BinaryMessageAdapter()
    with pytest.raises(BabelRadioError) as ei:
        ad.encode({"type": 1, "body": b"x"}, **kwargs)  # type: ignore[arg-type]
    assert ei.value.code == ErrorCode.PROTOCOL_INVALID


def test_passthrough_accepts_valid_integers() -> None:
    ad = PassthroughAdapter()
    frame = ad.encode(b"ok", sequence=0, timestamp_ns=0)
    assert frame.sequence == 0
    assert int(frame.timestamp_ns) == 0
    frame = ad.encode(b"ok", sequence=2**32 - 1, timestamp_ns=10**18)
    assert frame.sequence == 2**32 - 1
