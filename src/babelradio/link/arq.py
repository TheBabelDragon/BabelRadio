"""Deterministic stop-and-wait ARQ (caller-driven timeouts)."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from babelradio.core.errors import BabelRadioError, ErrorCode
from babelradio.core.frame import Frame, FrameHeader
from babelradio.core.types import TimestampNs

# Control payload layout markers (big-endian)
# DATA carries application payload after a 1-byte type tag when used as ARQ unit;
# ACK/NACK are short control frames.
ARQ_TYPE_DATA = 0x01
ARQ_TYPE_ACK = 0x02
ARQ_TYPE_NACK = 0x03


class ARQState(str, Enum):
    """Stop-and-wait ARQ states."""

    IDLE = "idle"
    WAITING_ACK = "waiting_ack"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class ARQConfig:
    """Retry limits for stop-and-wait ARQ."""

    max_retries: int = 3

    def __post_init__(self) -> None:
        if self.max_retries < 0:
            raise BabelRadioError(
                ErrorCode.CONFIG_INVALID,
                "max_retries must be >= 0",
                details={"max_retries": self.max_retries},
            )


@dataclass(frozen=True, slots=True)
class ARQEvent:
    """Structured diagnostic event from the ARQ state machine."""

    kind: str
    state: ARQState
    sequence: int | None = None
    retries: int = 0
    details: dict[str, Any] = field(default_factory=dict)


def pack_ack(sequence: int, *, nack: bool = False) -> bytes:
    """Build ACK or NACK control payload for sequence."""
    if sequence < 0 or sequence > 0xFFFFFFFF:
        raise BabelRadioError(
            ErrorCode.ARQ_MISMATCH,
            "ARQ sequence out of range",
            details={"sequence": sequence},
        )
    tag = ARQ_TYPE_NACK if nack else ARQ_TYPE_ACK
    return bytes([tag]) + sequence.to_bytes(4, "big")


def unpack_control(payload: bytes) -> tuple[int, int]:
    """Return (type_tag, sequence) from an ACK/NACK payload."""
    if len(payload) != 5:
        raise BabelRadioError(
            ErrorCode.ARQ_MISMATCH,
            "ARQ control payload must be 5 bytes",
            details={"length": len(payload)},
        )
    tag = payload[0]
    if tag not in (ARQ_TYPE_ACK, ARQ_TYPE_NACK):
        raise BabelRadioError(
            ErrorCode.ARQ_MISMATCH,
            f"unknown ARQ control type 0x{tag:02X}",
            details={"type": tag},
        )
    seq = int.from_bytes(payload[1:5], "big")
    return tag, seq


class StopAndWaitARQ:
    """Caller-driven stop-and-wait ARQ.

    Transmission is delegated to the caller (e.g. via RadioBackend). This
    machine only tracks outstanding DATA sequence, retries, and ACK validation.
    Timeouts are injected explicitly via :meth:`on_timeout` — no background timers.
    """

    def __init__(self, config: ARQConfig | None = None) -> None:
        self._config = config or ARQConfig()
        self._state = ARQState.IDLE
        self._outstanding: Frame | None = None
        self._outstanding_seq: int | None = None
        self._retries = 0
        self._events: list[ARQEvent] = []
        self._clock = 0

    @property
    def config(self) -> ARQConfig:
        return self._config

    @property
    def state(self) -> ARQState:
        return self._state

    @property
    def retries(self) -> int:
        return self._retries

    @property
    def outstanding_sequence(self) -> int | None:
        return self._outstanding_seq

    @property
    def events(self) -> list[ARQEvent]:
        return list(self._events)

    def _record(self, kind: str, **details: Any) -> ARQEvent:
        ev = ARQEvent(
            kind=kind,
            state=self._state,
            sequence=self._outstanding_seq,
            retries=self._retries,
            details=dict(details),
        )
        self._events.append(ev)
        return ev

    def reset(self) -> None:
        self._state = ARQState.IDLE
        self._outstanding = None
        self._outstanding_seq = None
        self._retries = 0

    def begin_send(self, frame: Frame) -> Frame:
        """Accept a DATA frame to send; transition to WAITING_ACK.

        Returns the same frame (caller performs actual transmission).
        """
        if self._state == ARQState.WAITING_ACK:
            raise BabelRadioError(
                ErrorCode.INVALID_STATE,
                "ARQ already waiting for ACK; cannot begin new send",
                details={"state": self._state.value, "seq": self._outstanding_seq},
            )
        if self._state == ARQState.FAILED:
            # Allow recovery: clear failure and start fresh
            self.reset()
        self._outstanding = frame
        self._outstanding_seq = frame.sequence
        self._retries = 0
        self._state = ARQState.WAITING_ACK
        self._record("send_data")
        return frame

    def on_ack(self, payload: bytes) -> ARQEvent:
        """Process an ACK control payload. Returns a diagnostic event."""
        tag, seq = unpack_control(payload)
        if tag != ARQ_TYPE_ACK:
            raise BabelRadioError(
                ErrorCode.ARQ_MISMATCH,
                "expected ACK control type",
                details={"type": tag},
            )
        if self._state != ARQState.WAITING_ACK:
            raise BabelRadioError(
                ErrorCode.ARQ_STALE,
                "ACK received while not waiting",
                details={"state": self._state.value, "ack_seq": seq},
            )
        if seq != self._outstanding_seq:
            raise BabelRadioError(
                ErrorCode.ARQ_STALE,
                "ACK sequence does not match outstanding DATA",
                details={"expected": self._outstanding_seq, "ack_seq": seq},
            )
        self._state = ARQState.IDLE
        self._outstanding = None
        done_seq = self._outstanding_seq
        self._outstanding_seq = None
        self._retries = 0
        return self._record("ack", ack_seq=done_seq)

    def on_nack(self, payload: bytes) -> Frame:
        """Process a NACK; return the DATA frame to retransmit (if retries remain)."""
        tag, seq = unpack_control(payload)
        if tag != ARQ_TYPE_NACK:
            raise BabelRadioError(
                ErrorCode.ARQ_MISMATCH,
                "expected NACK control type",
                details={"type": tag},
            )
        if self._state != ARQState.WAITING_ACK:
            raise BabelRadioError(
                ErrorCode.ARQ_STALE,
                "NACK received while not waiting",
                details={"state": self._state.value, "nack_seq": seq},
            )
        if seq != self._outstanding_seq:
            raise BabelRadioError(
                ErrorCode.ARQ_STALE,
                "NACK sequence does not match outstanding DATA",
                details={"expected": self._outstanding_seq, "nack_seq": seq},
            )
        return self._retry_or_fail("nack")

    def on_timeout(self) -> Frame:
        """Caller-driven timeout while WAITING_ACK; retry or fail."""
        if self._state != ARQState.WAITING_ACK:
            raise BabelRadioError(
                ErrorCode.INVALID_STATE,
                "timeout while ARQ not waiting for ACK",
                details={"state": self._state.value},
            )
        return self._retry_or_fail("timeout")

    def _retry_or_fail(self, reason: str) -> Frame:
        assert self._outstanding is not None
        if self._retries >= self._config.max_retries:
            self._state = ARQState.FAILED
            self._record(reason + "_exhausted")
            raise BabelRadioError(
                ErrorCode.ARQ_EXHAUSTED,
                f"ARQ retries exhausted after {reason}",
                details={
                    "sequence": self._outstanding_seq,
                    "retries": self._retries,
                    "max_retries": self._config.max_retries,
                    "reason": reason,
                },
            )
        self._retries += 1
        self._record(reason + "_retry")
        return self._outstanding

    def make_ack_frame(self, sequence: int, *, nack: bool = False) -> Frame:
        """Build a control Frame (ACK or NACK) for the given sequence."""
        payload = pack_ack(sequence, nack=nack)
        self._clock += 1000
        header = FrameHeader(
            sequence=sequence,  # echo DATA sequence
            timestamp_ns=TimestampNs(self._clock),
            length=len(payload),
            flags=0x01 if not nack else 0x02,
        )
        return Frame(header=header, payload=payload)
