"""Canonical versioned wire representation for BabelRadio frames.

Wire layout (big-endian), version 1:

  offset  size  field
  0       1     version (u8) = 1
  1       8     sequence (u64)
  9       8     timestamp_ns (u64)
  17      4     payload_length (u32)
  21      4     flags (u32)
  25      N     payload (N = payload_length)
  25+N    4     crc32c (u32) over bytes [0, 25+N)

Integrity uses CRC-32C (Castagnoli, poly 0x1EDC6F41). Calculated before
modulation; verified after demodulation. The receiver reconstructs a Frame
exclusively from recovered bytes — no side channel from the TX Frame object.
"""

from __future__ import annotations

import struct
from typing import Final

from babelradio.core.errors import BabelRadioError, ErrorCode
from babelradio.core.frame import Frame, FrameHeader
from babelradio.core.types import TimestampNs

WIRE_VERSION: Final[int] = 1
_HEADER_SIZE: Final[int] = 25  # version + seq + ts + length + flags
_CRC_SIZE: Final[int] = 4
_MIN_FRAME_SIZE: Final[int] = _HEADER_SIZE + _CRC_SIZE

# CRC-32C (Castagnoli) table-driven implementation — no external deps.
_CRC32C_POLY = 0x82F63B78  # reflected form of 0x1EDC6F41


def _make_crc32c_table() -> list[int]:
    table: list[int] = []
    for i in range(256):
        crc = i
        for _ in range(8):
            if crc & 1:
                crc = (crc >> 1) ^ _CRC32C_POLY
            else:
                crc >>= 1
        table.append(crc & 0xFFFFFFFF)
    return table


_CRC32C_TABLE = _make_crc32c_table()


def crc32c(data: bytes, init: int = 0xFFFFFFFF) -> int:
    """Compute CRC-32C (Castagnoli) over data. Returns unsigned 32-bit value."""
    crc = init
    for b in data:
        crc = _CRC32C_TABLE[(crc ^ b) & 0xFF] ^ (crc >> 8)
    return (crc ^ 0xFFFFFFFF) & 0xFFFFFFFF


def serialize_frame(frame: Frame) -> bytes:
    """Serialize a Frame to the versioned wire representation with CRC-32C.

    Metadata is intentionally not on the wire (application-local only).
    """
    if frame.header.sequence < 0 or frame.header.sequence > 0xFFFFFFFFFFFFFFFF:
        raise BabelRadioError(
            ErrorCode.INVALID_FRAME,
            "sequence out of range for wire format",
            details={"sequence": frame.header.sequence},
        )
    ts = int(frame.header.timestamp_ns)
    if ts < 0 or ts > 0xFFFFFFFFFFFFFFFF:
        raise BabelRadioError(
            ErrorCode.INVALID_FRAME,
            "timestamp_ns out of range for wire format",
            details={"timestamp_ns": ts},
        )
    length = len(frame.payload)
    if length != frame.header.length:
        raise BabelRadioError(
            ErrorCode.INVALID_FRAME,
            "payload length does not match header",
            details={"payload_len": length, "header_length": frame.header.length},
        )
    if length > 0xFFFFFFFF:
        raise BabelRadioError(
            ErrorCode.INVALID_FRAME,
            "payload too large for wire format",
            details={"length": length},
        )
    flags = frame.header.flags & 0xFFFFFFFF
    body = struct.pack(
        ">BQQII",
        WIRE_VERSION,
        frame.header.sequence,
        ts,
        length,
        flags,
    )
    body += frame.payload
    checksum = crc32c(body)
    return body + struct.pack(">I", checksum)


def deserialize_frame(data: bytes) -> Frame:
    """Reconstruct a Frame exclusively from wire bytes.

    Validates version, length, truncation, and CRC-32C. Raises BabelRadioError
    on any integrity or format failure.
    """
    if len(data) < _MIN_FRAME_SIZE:
        raise BabelRadioError(
            ErrorCode.FRAME_TRUNCATED,
            f"frame too short: {len(data)} bytes (min {_MIN_FRAME_SIZE})",
            details={"length": len(data), "min": _MIN_FRAME_SIZE},
        )
    version = data[0]
    if version != WIRE_VERSION:
        raise BabelRadioError(
            ErrorCode.UNSUPPORTED_VERSION,
            f"unsupported frame version {version} (expected {WIRE_VERSION})",
            details={"version": version, "expected": WIRE_VERSION},
        )
    sequence, timestamp_ns, length, flags = struct.unpack_from(">QQII", data, 1)
    total_expected = _HEADER_SIZE + length + _CRC_SIZE
    if len(data) < total_expected:
        raise BabelRadioError(
            ErrorCode.FRAME_TRUNCATED,
            f"frame truncated: got {len(data)} bytes, need {total_expected}",
            details={"got": len(data), "expected": total_expected, "payload_length": length},
        )
    if len(data) > total_expected:
        raise BabelRadioError(
            ErrorCode.INVALID_FRAME,
            f"frame has trailing bytes: got {len(data)}, expected {total_expected}",
            details={"got": len(data), "expected": total_expected},
        )
    payload = data[_HEADER_SIZE : _HEADER_SIZE + length]
    stored_crc = struct.unpack_from(">I", data, _HEADER_SIZE + length)[0]
    body = data[: _HEADER_SIZE + length]
    computed = crc32c(body)
    if stored_crc != computed:
        raise BabelRadioError(
            ErrorCode.CRC_MISMATCH,
            "CRC-32C mismatch after demodulation",
            details={"stored": stored_crc, "computed": computed},
        )
    header = FrameHeader(
        sequence=sequence,
        timestamp_ns=TimestampNs(timestamp_ns),
        length=length,
        flags=flags,
    )
    return Frame(header=header, payload=payload, metadata={})
