"""Tests for versioned wire frame serialization and CRC-32C integrity."""

from __future__ import annotations

import struct

import pytest

from babelradio.core.errors import BabelRadioError, ErrorCode
from babelradio.core.frame import Frame, FrameHeader
from babelradio.core.types import TimestampNs
from babelradio.core.wire import (
    WIRE_VERSION,
    crc32c,
    deserialize_frame,
    serialize_frame,
)
from babelradio.phy.channel import ChannelConfig, SoftwareChannel
from babelradio.phy.modulation import QPSKDemodulator, QPSKModulator
from babelradio.pipeline import BasebandPipeline


def _frame(payload: bytes, *, seq: int = 7, ts: int = 12345, flags: int = 0) -> Frame:
    return Frame(
        header=FrameHeader(
            sequence=seq,
            timestamp_ns=TimestampNs(ts),
            length=len(payload),
            flags=flags,
        ),
        payload=payload,
    )


def test_crc32c_known_vector() -> None:
    # RFC 3720 Appendix B.4: CRC32C("123456789") = 0xE3069283
    assert crc32c(b"123456789") == 0xE3069283


def test_serialize_roundtrip() -> None:
    original = _frame(b"hello wire", seq=42, ts=999, flags=3)
    wire = serialize_frame(original)
    recovered = deserialize_frame(wire)
    assert recovered.sequence == 42
    assert recovered.timestamp_ns == TimestampNs(999)
    assert recovered.header.flags == 3
    assert recovered.payload == b"hello wire"
    assert recovered.header.length == len(b"hello wire")


def test_empty_payload() -> None:
    original = _frame(b"", seq=0, ts=0)
    recovered = deserialize_frame(serialize_frame(original))
    assert recovered.payload == b""
    assert recovered.sequence == 0


def test_crc_mismatch() -> None:
    wire = bytearray(serialize_frame(_frame(b"data")))
    wire[-1] ^= 0xFF
    with pytest.raises(BabelRadioError) as ei:
        deserialize_frame(bytes(wire))
    assert ei.value.code == ErrorCode.CRC_MISMATCH


def test_payload_corruption_detected() -> None:
    wire = bytearray(serialize_frame(_frame(b"ABCDEFGH")))
    wire[25] ^= 0x01
    with pytest.raises(BabelRadioError) as ei:
        deserialize_frame(bytes(wire))
    assert ei.value.code == ErrorCode.CRC_MISMATCH


def test_header_corruption_detected() -> None:
    wire = bytearray(serialize_frame(_frame(b"x")))
    wire[5] ^= 0x01
    with pytest.raises(BabelRadioError) as ei:
        deserialize_frame(bytes(wire))
    assert ei.value.code == ErrorCode.CRC_MISMATCH


def test_truncated_frame() -> None:
    wire = serialize_frame(_frame(b"abcdefgh"))
    with pytest.raises(BabelRadioError) as ei:
        deserialize_frame(wire[:20])
    assert ei.value.code == ErrorCode.FRAME_TRUNCATED


def test_truncated_after_header() -> None:
    wire = serialize_frame(_frame(b"abcdefgh"))
    with pytest.raises(BabelRadioError) as ei:
        deserialize_frame(wire[:-5])
    assert ei.value.code == ErrorCode.FRAME_TRUNCATED


def test_unsupported_version() -> None:
    wire = bytearray(serialize_frame(_frame(b"v")))
    body = bytes([99]) + wire[1:-4]
    bad = body + struct.pack(">I", crc32c(body))
    with pytest.raises(BabelRadioError) as ei:
        deserialize_frame(bad)
    assert ei.value.code == ErrorCode.UNSUPPORTED_VERSION


def test_full_iq_transport_recovery() -> None:
    """Receiver recovers complete frame from IQ without original Frame object."""
    pipe = BasebandPipeline(
        modulation="qpsk",
        channel=ChannelConfig(gain=1.0, noise_std=0.0, seed=0),
    )
    result = pipe.run(b"transport integrity payload")
    assert result.verified
    assert result.recovered_frame.sequence == result.original_frame.sequence
    assert result.recovered_frame.timestamp_ns == result.original_frame.timestamp_ns
    assert result.recovered_frame.payload == result.original_frame.payload
    assert len(result.wire_bytes) >= 29
    assert result.recovered_wire == result.wire_bytes


def test_bit_flip_on_wire_before_modulate_caught_after_demod() -> None:
    """If wire is corrupted after serialize but before a clean channel, CRC fails."""
    frame = _frame(b"flip-me")
    wire = bytearray(serialize_frame(frame))
    wire[30] ^= 0x01
    mod = QPSKModulator()
    dem = QPSKDemodulator()
    block = mod.modulate_bytes(bytes(wire), sample_rate_hz=1e6)
    rx = SoftwareChannel(ChannelConfig()).apply(block)
    recovered_bytes = dem.demodulate_bytes(rx, expected_bytes=len(wire))
    with pytest.raises(BabelRadioError) as ei:
        deserialize_frame(recovered_bytes)
    assert ei.value.code == ErrorCode.CRC_MISMATCH


def test_wire_version_constant() -> None:
    assert WIRE_VERSION == 1
