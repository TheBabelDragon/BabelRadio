"""babelradio-link — framing, sequencing, fragmentation, reliability."""

from __future__ import annotations

from babelradio.core.errors import BabelRadioError, ErrorCode
from babelradio.core.frame import Frame
from babelradio.core.types import TimestampNs
from babelradio.link.arq import (
    ARQConfig,
    ARQEvent,
    ARQState,
    StopAndWaitARQ,
    pack_ack,
    unpack_control,
)
from babelradio.link.fragment import (
    FragmentConfig,
    Fragmenter,
    FragmentHeader,
    Reassembler,
    ReassemblyResult,
    ReassemblyStatus,
    pack_fragment_payload,
    unpack_fragment_payload,
)


class SequenceTracker:
    """Tracks monotonic sequence numbers and detects gaps / reordering."""

    def __init__(self, *, start: int = 0, strict: bool = True) -> None:
        self._expected = start
        self._strict = strict
        self._last_seen: int | None = None

    @property
    def expected(self) -> int:
        return self._expected

    @property
    def last_seen(self) -> int | None:
        return self._last_seen

    def observe(self, sequence: int) -> None:
        if sequence < 0:
            raise BabelRadioError(
                ErrorCode.INVALID_FRAME,
                "sequence must be non-negative",
                details={"sequence": sequence},
            )
        if self._last_seen is not None and sequence < self._last_seen:
            raise BabelRadioError(
                ErrorCode.SEQUENCE_REORDER,
                f"sequence {sequence} reorders after {self._last_seen}",
                details={"sequence": sequence, "last_seen": self._last_seen},
            )
        if self._strict and sequence != self._expected:
            raise BabelRadioError(
                ErrorCode.SEQUENCE_GAP,
                f"expected sequence {self._expected}, got {sequence}",
                details={"expected": self._expected, "got": sequence},
            )
        self._last_seen = sequence
        self._expected = sequence + 1

    def reset(self, start: int = 0) -> None:
        self._expected = start
        self._last_seen = None


class TimestampTracker:
    """Ensures monotonic timestamps."""

    def __init__(self) -> None:
        self._last: TimestampNs | None = None

    @property
    def last(self) -> TimestampNs | None:
        return self._last

    def observe(self, ts: TimestampNs) -> None:
        if self._last is not None and ts < self._last:
            raise BabelRadioError(
                ErrorCode.TIMESTAMP_REGRESSION,
                f"timestamp {ts} regresses after {self._last}",
                details={"timestamp": int(ts), "last": int(self._last)},
            )
        self._last = ts

    def reset(self) -> None:
        self._last = None


class Framer:
    """Builds and validates canonical frames."""

    def __init__(self) -> None:
        self._seq = SequenceTracker()
        self._ts = TimestampTracker()

    @property
    def sequence_tracker(self) -> SequenceTracker:
        return self._seq

    @property
    def timestamp_tracker(self) -> TimestampTracker:
        return self._ts

    def validate(self, frame: Frame) -> None:
        """Validate header consistency and track sequence/timestamp."""
        if len(frame.payload) != frame.header.length:
            raise BabelRadioError(
                ErrorCode.INVALID_FRAME,
                "payload length does not match header",
                details={
                    "payload_len": len(frame.payload),
                    "header_length": frame.header.length,
                },
            )
        self._seq.observe(frame.sequence)
        self._ts.observe(frame.timestamp_ns)

    def reset(self) -> None:
        self._seq.reset()
        self._ts.reset()


__all__ = [
    "SequenceTracker",
    "TimestampTracker",
    "Framer",
    "FragmentConfig",
    "FragmentHeader",
    "Fragmenter",
    "Reassembler",
    "ReassemblyResult",
    "ReassemblyStatus",
    "pack_fragment_payload",
    "unpack_fragment_payload",
    "ARQConfig",
    "ARQEvent",
    "ARQState",
    "StopAndWaitARQ",
    "pack_ack",
    "unpack_control",
]
