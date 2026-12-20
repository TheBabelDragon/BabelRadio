"""Typed errors and structured diagnostics for BabelRadio."""

from __future__ import annotations

from enum import Enum
from typing import Any


class ErrorCode(str, Enum):
    """Canonical error codes. Stable for diagnostics and logging."""

    # Lifecycle
    INVALID_STATE = "invalid_state"
    NOT_CONFIGURED = "not_configured"
    NOT_ARMED = "not_armed"
    ALREADY_RUNNING = "already_running"
    NOT_RUNNING = "not_running"

    # Authorization / safety
    TRANSMIT_NOT_AUTHORIZED = "transmit_not_authorized"
    BACKEND_NOT_AUTHORIZED = "backend_not_authorized"
    CAPABILITY_MISSING = "capability_missing"

    # Framing / pipeline
    INVALID_FRAME = "invalid_frame"
    SEQUENCE_GAP = "sequence_gap"
    SEQUENCE_REORDER = "sequence_reorder"
    TIMESTAMP_REGRESSION = "timestamp_regression"
    FRAME_TRUNCATED = "frame_truncated"
    CRC_MISMATCH = "crc_mismatch"
    UNSUPPORTED_VERSION = "unsupported_version"

    # Trace / replay
    TRACE_CORRUPT = "trace_corrupt"
    REPLAY_MISMATCH = "replay_mismatch"
    TRACE_EMPTY = "trace_empty"

    # PHY / baseband
    INVALID_SAMPLE = "invalid_sample"
    INVALID_SAMPLE_RATE = "invalid_sample_rate"
    INCOMPLETE_SYMBOL = "incomplete_symbol"
    DEMOD_FAILED = "demod_failed"
    BIT_ALIGNMENT = "bit_alignment"
    CHANNEL_CONFIG = "channel_config"
    PIPELINE_CORRUPT = "pipeline_corrupt"

    # Link reliability (v0.3)
    FRAGMENT_INVALID = "fragment_invalid"
    FRAGMENT_CONFLICT = "fragment_conflict"
    FRAGMENT_INCOMPLETE = "fragment_incomplete"
    MESSAGE_TOO_LARGE = "message_too_large"
    REASSEMBLY_LIMIT = "reassembly_limit"
    ARQ_TIMEOUT = "arq_timeout"
    ARQ_EXHAUSTED = "arq_exhausted"
    ARQ_STALE = "arq_stale"
    ARQ_MISMATCH = "arq_mismatch"
    PROTOCOL_INVALID = "protocol_invalid"

    # Hardware / streaming (v0.4)
    HARDWARE_ERROR = "hardware_error"
    HARDWARE_UNAVAILABLE = "hardware_unavailable"
    STREAM_TIMEOUT = "stream_timeout"
    STREAM_OVERFLOW = "stream_overflow"
    STREAM_UNDERFLOW = "stream_underflow"
    STREAM_ERROR = "stream_error"
    DRIVER_ERROR = "driver_error"

    # General
    CONFIG_INVALID = "config_invalid"
    INTERNAL = "internal"
    NOT_IMPLEMENTED = "not_implemented"


class BabelRadioError(Exception):
    """Base exception with structured diagnostics."""

    def __init__(
        self,
        code: ErrorCode,
        message: str,
        *,
        details: dict[str, Any] | None = None,
        cause: Exception | None = None,
    ) -> None:
        self.code = code
        self.message = message
        self.details = details or {}
        self.cause = cause
        super().__init__(f"[{code.value}] {message}")

    def to_dict(self) -> dict[str, Any]:
        """Structured diagnostic payload."""
        payload: dict[str, Any] = {
            "code": self.code.value,
            "message": self.message,
            "details": self.details,
        }
        if self.cause is not None:
            payload["cause"] = str(self.cause)
        return payload
