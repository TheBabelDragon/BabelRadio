"""Tests for canonical Frame representation."""

import pytest

from babelradio.core.errors import BabelRadioError, ErrorCode
from babelradio.core.frame import Frame, FrameHeader
from babelradio.core.types import TimestampNs


def test_frame_roundtrip_dict() -> None:
    header = FrameHeader(sequence=7, timestamp_ns=TimestampNs(1_000_000), length=4)
    frame = Frame(header=header, payload=b"\x01\x02\x03\x04", metadata={"src": "sim"})
    data = frame.to_dict()
    restored = Frame.from_dict(data)
    assert restored.sequence == 7
    assert restored.timestamp_ns == TimestampNs(1_000_000)
    assert restored.payload == b"\x01\x02\x03\x04"
    assert restored.metadata["src"] == "sim"
    assert restored.content_hash() == frame.content_hash()


def test_frame_payload_length_mismatch() -> None:
    header = FrameHeader(sequence=0, timestamp_ns=TimestampNs(0), length=2)
    with pytest.raises(ValueError):
        Frame(header=header, payload=b"\x00")


def test_frame_content_hash_stable() -> None:
    header = FrameHeader(sequence=1, timestamp_ns=TimestampNs(42), length=3)
    a = Frame(header=header, payload=b"abc")
    b = Frame(header=header, payload=b"abc")
    assert a.content_hash() == b.content_hash()
    c = Frame(
        header=FrameHeader(sequence=1, timestamp_ns=TimestampNs(42), length=3),
        payload=b"abd",
    )
    assert a.content_hash() != c.content_hash()


def test_from_dict_hash_mismatch() -> None:
    header = FrameHeader(sequence=0, timestamp_ns=TimestampNs(0), length=1)
    frame = Frame(header=header, payload=b"x")
    data = frame.to_dict()
    data["content_hash"] = "0" * 64
    with pytest.raises(BabelRadioError) as ei:
        Frame.from_dict(data)
    assert ei.value.code == ErrorCode.TRACE_CORRUPT


def test_frame_metadata_json_lists() -> None:
    """to_dict must emit plain list (not tuple) for nested sequences."""
    header = FrameHeader(sequence=0, timestamp_ns=TimestampNs(0), length=0)
    frame = Frame(header=header, payload=b"", metadata={"tags": ["a", "b"], "n": {"x": 1}})
    data = frame.to_dict()
    assert isinstance(data["metadata"], dict)
    assert isinstance(data["metadata"]["tags"], list)
    assert data["metadata"]["tags"] == ["a", "b"]
    assert data["metadata"]["n"]["x"] == 1
    # returned frame.metadata remains immutable
    with pytest.raises(TypeError):
        frame.metadata["tags"] = []  # type: ignore[index]
