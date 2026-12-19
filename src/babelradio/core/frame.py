"""Canonical frame representation for the BabelRadio pipeline."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from babelradio.core.types import TimestampNs, freeze_metadata, thaw_metadata


@dataclass(frozen=True, slots=True)
class FrameHeader:
    """Immutable header for a radio frame.

    sequence: monotonic sequence number assigned by the link layer.
    timestamp_ns: monotonic timestamp in nanoseconds.
    length: payload length in bytes.
    flags: bitfield for future use (0 in v0.1).
    """

    sequence: int
    timestamp_ns: TimestampNs
    length: int
    flags: int = 0

    def __post_init__(self) -> None:
        if self.sequence < 0:
            raise ValueError("sequence must be non-negative")
        if self.timestamp_ns < 0:
            raise ValueError("timestamp_ns must be non-negative")
        if self.length < 0:
            raise ValueError("length must be non-negative")


@dataclass(frozen=True, slots=True)
class Frame:
    """Canonical frame that traverses the pipeline.

    The frame is the unit of identity for record/replay. Two frames are
    considered identical when their headers and payloads match byte-for-byte.
    ``metadata`` is recursively frozen so callers cannot mutate nested
    structures through the returned reference.
    """

    header: FrameHeader
    payload: bytes
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if len(self.payload) != self.header.length:
            raise ValueError(
                f"payload length {len(self.payload)} != header.length {self.header.length}"
            )
        object.__setattr__(self, "metadata", freeze_metadata(dict(self.metadata)))

    @property
    def sequence(self) -> int:
        return self.header.sequence

    @property
    def timestamp_ns(self) -> TimestampNs:
        return self.header.timestamp_ns

    def content_hash(self) -> str:
        """SHA-256 of header fields + payload. Used for replay verification."""
        h = hashlib.sha256()
        h.update(self.header.sequence.to_bytes(8, "big"))
        h.update(int(self.header.timestamp_ns).to_bytes(8, "big"))
        h.update(self.header.length.to_bytes(4, "big"))
        h.update(self.header.flags.to_bytes(4, "big"))
        h.update(self.payload)
        return h.hexdigest()

    def to_dict(self) -> dict[str, Any]:
        """Serializable representation for traces (plain dict/list JSON tree)."""
        return {
            "sequence": self.header.sequence,
            "timestamp_ns": int(self.header.timestamp_ns),
            "length": self.header.length,
            "flags": self.header.flags,
            "payload_hex": self.payload.hex(),
            "metadata": thaw_metadata(self.metadata),
            "content_hash": self.content_hash(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Frame:
        """Reconstruct a Frame from a to_dict() payload."""
        header = FrameHeader(
            sequence=int(data["sequence"]),
            timestamp_ns=TimestampNs(int(data["timestamp_ns"])),
            length=int(data["length"]),
            flags=int(data.get("flags", 0)),
        )
        payload = bytes.fromhex(data["payload_hex"])
        metadata = dict(data.get("metadata", {}))
        frame = cls(header=header, payload=payload, metadata=metadata)
        expected = data.get("content_hash")
        if expected is not None and frame.content_hash() != expected:
            from babelradio.core.errors import BabelRadioError, ErrorCode

            raise BabelRadioError(
                ErrorCode.TRACE_CORRUPT,
                "content_hash mismatch on frame reconstruction",
                details={"expected": expected, "actual": frame.content_hash()},
            )
        return frame
