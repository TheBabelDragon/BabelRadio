"""Deterministic link-layer fragmentation and reassembly."""

from __future__ import annotations

import struct
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from babelradio.core.errors import BabelRadioError, ErrorCode
from babelradio.core.frame import Frame, FrameHeader
from babelradio.core.types import TimestampNs

# Binary fragment header layout (big-endian), 14 bytes:
#   magic u16 = 0xBF01
#   message_id u32
#   fragment_index u16
#   fragment_count u16
#   total_length u32
_FRAG_MAGIC = 0xBF01
_FRAG_HEADER_FMT = ">HIHHI"
_FRAG_HEADER_SIZE = struct.calcsize(_FRAG_HEADER_FMT)  # 14


@dataclass(frozen=True, slots=True)
class FragmentHeader:
    """Control fields carried with every fragment frame payload."""

    message_id: int
    fragment_index: int
    fragment_count: int
    total_length: int

    def __post_init__(self) -> None:
        if self.message_id < 0 or self.message_id > 0xFFFFFFFF:
            raise BabelRadioError(
                ErrorCode.FRAGMENT_INVALID,
                "message_id out of range",
                details={"message_id": self.message_id},
            )
        if self.fragment_count < 1 or self.fragment_count > 0xFFFF:
            raise BabelRadioError(
                ErrorCode.FRAGMENT_INVALID,
                "fragment_count must be in 1..65535",
                details={"fragment_count": self.fragment_count},
            )
        if self.fragment_index < 0 or self.fragment_index >= self.fragment_count:
            raise BabelRadioError(
                ErrorCode.FRAGMENT_INVALID,
                "fragment_index out of range",
                details={
                    "fragment_index": self.fragment_index,
                    "fragment_count": self.fragment_count,
                },
            )
        if self.total_length < 0 or self.total_length > 0xFFFFFFFF:
            raise BabelRadioError(
                ErrorCode.FRAGMENT_INVALID,
                "total_length out of range",
                details={"total_length": self.total_length},
            )


@dataclass(frozen=True, slots=True)
class FragmentConfig:
    """Fragmentation / reassembly limits."""

    max_payload: int = 256
    max_message_size: int = 1_048_576
    max_incomplete: int = 16

    def __post_init__(self) -> None:
        if self.max_payload < 1:
            raise BabelRadioError(
                ErrorCode.CONFIG_INVALID,
                "max_payload must be >= 1",
                details={"max_payload": self.max_payload},
            )
        if self.max_message_size < 1:
            raise BabelRadioError(
                ErrorCode.CONFIG_INVALID,
                "max_message_size must be >= 1",
                details={"max_message_size": self.max_message_size},
            )
        if self.max_incomplete < 1:
            raise BabelRadioError(
                ErrorCode.CONFIG_INVALID,
                "max_incomplete must be >= 1",
                details={"max_incomplete": self.max_incomplete},
            )


def pack_fragment_payload(header: FragmentHeader, chunk: bytes) -> bytes:
    """Serialize fragment header + chunk into a frame payload."""
    body = struct.pack(
        _FRAG_HEADER_FMT,
        _FRAG_MAGIC,
        header.message_id,
        header.fragment_index,
        header.fragment_count,
        header.total_length,
    )
    return body + chunk


def unpack_fragment_payload(payload: bytes) -> tuple[FragmentHeader, bytes]:
    """Parse a frame payload into fragment header and chunk."""
    if len(payload) < _FRAG_HEADER_SIZE:
        raise BabelRadioError(
            ErrorCode.FRAGMENT_INVALID,
            "payload shorter than fragment header",
            details={"length": len(payload), "min": _FRAG_HEADER_SIZE},
        )
    magic, msg_id, idx, count, total = struct.unpack_from(_FRAG_HEADER_FMT, payload, 0)
    if magic != _FRAG_MAGIC:
        raise BabelRadioError(
            ErrorCode.FRAGMENT_INVALID,
            f"bad fragment magic 0x{magic:04X}",
            details={"magic": magic, "expected": _FRAG_MAGIC},
        )
    header = FragmentHeader(
        message_id=msg_id,
        fragment_index=idx,
        fragment_count=count,
        total_length=total,
    )
    return header, payload[_FRAG_HEADER_SIZE:]


class Fragmenter:
    """Split a message into deterministic fragment frames."""

    def __init__(self, config: FragmentConfig | None = None) -> None:
        self._config = config or FragmentConfig()
        self._next_message_id = 0
        self._seq = 0
        self._clock = 0

    @property
    def config(self) -> FragmentConfig:
        return self._config

    def _next_header(self, payload_len: int) -> FrameHeader:
        self._clock += 1000
        seq = self._seq
        self._seq += 1
        return FrameHeader(
            sequence=seq,
            timestamp_ns=TimestampNs(self._clock),
            length=payload_len,
        )

    def fragment(
        self,
        message: bytes,
        *,
        message_id: int | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> list[Frame]:
        """Return one or more frames carrying fragments of ``message``."""
        if not isinstance(message, (bytes, bytearray)):
            raise BabelRadioError(
                ErrorCode.FRAGMENT_INVALID,
                "message must be bytes",
                details={"type": type(message).__name__},
            )
        data = bytes(message)
        if len(data) > self._config.max_message_size:
            raise BabelRadioError(
                ErrorCode.MESSAGE_TOO_LARGE,
                f"message length {len(data)} exceeds max_message_size "
                f"{self._config.max_message_size}",
                details={"length": len(data), "max": self._config.max_message_size},
            )
        if message_id is None:
            message_id = self._next_message_id
            self._next_message_id = (self._next_message_id + 1) & 0xFFFFFFFF
        elif message_id < 0 or message_id > 0xFFFFFFFF:
            raise BabelRadioError(
                ErrorCode.FRAGMENT_INVALID,
                "message_id out of range",
                details={"message_id": message_id},
            )

        chunk_size = self._config.max_payload
        if len(data) == 0:
            fh = FragmentHeader(
                message_id=message_id,
                fragment_index=0,
                fragment_count=1,
                total_length=0,
            )
            payload = pack_fragment_payload(fh, b"")
            frame = Frame(
                header=self._next_header(len(payload)),
                payload=payload,
                metadata=dict(metadata or {}),
            )
            return [frame]

        count = (len(data) + chunk_size - 1) // chunk_size
        if count > 0xFFFF:
            raise BabelRadioError(
                ErrorCode.MESSAGE_TOO_LARGE,
                "too many fragments for 16-bit fragment_count",
                details={"fragment_count": count},
            )
        frames: list[Frame] = []
        for i in range(count):
            start = i * chunk_size
            chunk = data[start : start + chunk_size]
            fh = FragmentHeader(
                message_id=message_id,
                fragment_index=i,
                fragment_count=count,
                total_length=len(data),
            )
            payload = pack_fragment_payload(fh, chunk)
            frames.append(
                Frame(
                    header=self._next_header(len(payload)),
                    payload=payload,
                    metadata=dict(metadata or {}),
                )
            )
        return frames


def expected_fragment_count(total_length: int, max_payload: int) -> int:
    """Canonical fragment count for a message of total_length bytes."""
    if total_length < 0:
        raise BabelRadioError(
            ErrorCode.FRAGMENT_INVALID,
            "total_length must be non-negative",
            details={"total_length": total_length},
        )
    if total_length == 0:
        return 1
    return (total_length + max_payload - 1) // max_payload


def validate_fragment_geometry(
    header: FragmentHeader,
    chunk: bytes,
    *,
    max_payload: int,
    max_message_size: int,
) -> None:
    """Reject impossible or oversized fragment declarations and chunks."""
    if header.total_length > max_message_size:
        raise BabelRadioError(
            ErrorCode.MESSAGE_TOO_LARGE,
            "fragment declares total_length above max_message_size",
            details={"total_length": header.total_length, "max": max_message_size},
        )
    if len(chunk) > max_payload:
        raise BabelRadioError(
            ErrorCode.FRAGMENT_INVALID,
            "chunk exceeds max_payload",
            details={"chunk_len": len(chunk), "max_payload": max_payload},
        )
    expected = expected_fragment_count(header.total_length, max_payload)
    if header.fragment_count != expected:
        raise BabelRadioError(
            ErrorCode.FRAGMENT_INVALID,
            "fragment_count inconsistent with total_length and max_payload",
            details={
                "fragment_count": header.fragment_count,
                "expected": expected,
                "total_length": header.total_length,
                "max_payload": max_payload,
            },
        )
    if header.total_length == 0:
        if len(chunk) != 0:
            raise BabelRadioError(
                ErrorCode.FRAGMENT_INVALID,
                "empty message fragment must carry an empty chunk",
                details={"chunk_len": len(chunk)},
            )
        return
    # Non-final fragments must be full size; final fragment is the remainder.
    if header.fragment_index < header.fragment_count - 1:
        if len(chunk) != max_payload:
            raise BabelRadioError(
                ErrorCode.FRAGMENT_INVALID,
                "non-final fragment chunk must equal max_payload",
                details={
                    "fragment_index": header.fragment_index,
                    "chunk_len": len(chunk),
                    "max_payload": max_payload,
                },
            )
    else:
        remainder = header.total_length % max_payload
        expected_last = max_payload if remainder == 0 else remainder
        if len(chunk) != expected_last:
            raise BabelRadioError(
                ErrorCode.FRAGMENT_INVALID,
                "final fragment chunk length does not match remainder",
                details={
                    "chunk_len": len(chunk),
                    "expected_last": expected_last,
                    "total_length": header.total_length,
                    "max_payload": max_payload,
                },
            )


class ReassemblyStatus(str, Enum):
    """Outcome of offering a fragment to the reassembler."""

    NEED_MORE = "need_more"
    COMPLETE = "complete"
    DUPLICATE = "duplicate"


@dataclass
class ReassemblyResult:
    """Result of ingesting one fragment frame."""

    status: ReassemblyStatus
    message_id: int
    message: bytes | None = None
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class _Incomplete:
    total_length: int
    fragment_count: int
    chunks: dict[int, bytes]
    received: int = 0
    accumulated_bytes: int = 0


class Reassembler:
    """Bounded, deterministic message reassembly from fragment frames."""

    def __init__(self, config: FragmentConfig | None = None) -> None:
        self._config = config or FragmentConfig()
        self._incomplete: dict[int, _Incomplete] = {}

    @property
    def config(self) -> FragmentConfig:
        return self._config

    @property
    def incomplete_count(self) -> int:
        return len(self._incomplete)

    def reset(self) -> None:
        self._incomplete.clear()

    def _drop(self, message_id: int) -> None:
        self._incomplete.pop(message_id, None)

    def offer(self, frame: Frame) -> ReassemblyResult:
        """Ingest one fragment-bearing frame; return completion status."""
        header, chunk = unpack_fragment_payload(frame.payload)

        # Geometry / size checks before allocating incomplete state.
        try:
            validate_fragment_geometry(
                header,
                chunk,
                max_payload=self._config.max_payload,
                max_message_size=self._config.max_message_size,
            )
        except BabelRadioError:
            # Invalid terminal/geometry must not leave a poisoned incomplete entry.
            if header.message_id in self._incomplete:
                self._drop(header.message_id)
            raise

        entry = self._incomplete.get(header.message_id)
        if entry is None:
            if len(self._incomplete) >= self._config.max_incomplete:
                raise BabelRadioError(
                    ErrorCode.REASSEMBLY_LIMIT,
                    "too many incomplete messages",
                    details={
                        "incomplete": len(self._incomplete),
                        "max": self._config.max_incomplete,
                    },
                )
            entry = _Incomplete(
                total_length=header.total_length,
                fragment_count=header.fragment_count,
                chunks={},
            )
            self._incomplete[header.message_id] = entry
        else:
            if (
                entry.total_length != header.total_length
                or entry.fragment_count != header.fragment_count
            ):
                raise BabelRadioError(
                    ErrorCode.FRAGMENT_CONFLICT,
                    "inconsistent fragment headers for message",
                    details={
                        "message_id": header.message_id,
                        "existing_total": entry.total_length,
                        "new_total": header.total_length,
                        "existing_count": entry.fragment_count,
                        "new_count": header.fragment_count,
                    },
                )

        if header.fragment_index in entry.chunks:
            existing = entry.chunks[header.fragment_index]
            if existing != chunk:
                raise BabelRadioError(
                    ErrorCode.FRAGMENT_CONFLICT,
                    "duplicate fragment with conflicting data",
                    details={
                        "message_id": header.message_id,
                        "fragment_index": header.fragment_index,
                    },
                )
            return ReassemblyResult(
                status=ReassemblyStatus.DUPLICATE,
                message_id=header.message_id,
                details={"fragment_index": header.fragment_index},
            )

        # Resource accounting: reject overflow before storing.
        new_total = entry.accumulated_bytes + len(chunk)
        if new_total > entry.total_length:
            self._drop(header.message_id)
            raise BabelRadioError(
                ErrorCode.FRAGMENT_INVALID,
                "accumulated chunk bytes exceed total_length",
                details={
                    "message_id": header.message_id,
                    "accumulated": new_total,
                    "total_length": entry.total_length,
                },
            )
        if new_total > self._config.max_message_size:
            self._drop(header.message_id)
            raise BabelRadioError(
                ErrorCode.MESSAGE_TOO_LARGE,
                "accumulated chunk bytes exceed max_message_size",
                details={
                    "message_id": header.message_id,
                    "accumulated": new_total,
                    "max": self._config.max_message_size,
                },
            )

        entry.chunks[header.fragment_index] = chunk
        entry.received += 1
        entry.accumulated_bytes = new_total

        if entry.received < entry.fragment_count:
            return ReassemblyResult(
                status=ReassemblyStatus.NEED_MORE,
                message_id=header.message_id,
                details={
                    "received": entry.received,
                    "fragment_count": entry.fragment_count,
                    "accumulated_bytes": entry.accumulated_bytes,
                },
            )

        # Assemble in order; always clear incomplete state on terminal outcome.
        try:
            parts: list[bytes] = []
            for i in range(entry.fragment_count):
                if i not in entry.chunks:
                    raise BabelRadioError(
                        ErrorCode.FRAGMENT_INCOMPLETE,
                        f"missing fragment {i}",
                        details={"message_id": header.message_id, "missing": i},
                    )
                parts.append(entry.chunks[i])
            message = b"".join(parts)
            if len(message) != entry.total_length:
                raise BabelRadioError(
                    ErrorCode.FRAGMENT_INVALID,
                    "reassembled length does not match total_length",
                    details={
                        "message_id": header.message_id,
                        "got": len(message),
                        "expected": entry.total_length,
                    },
                )
        except BabelRadioError:
            self._drop(header.message_id)
            raise
        self._drop(header.message_id)
        return ReassemblyResult(
            status=ReassemblyStatus.COMPLETE,
            message_id=header.message_id,
            message=message,
        )
