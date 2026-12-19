"""babelradio-protocol — pluggable protocol adapters."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from babelradio.core.errors import BabelRadioError, ErrorCode
from babelradio.core.frame import Frame, FrameHeader
from babelradio.core.types import TimestampNs


def _require_nonneg_int(name: str, value: Any) -> int:
    """Coerce and validate a non-negative integer field."""
    if isinstance(value, bool) or not isinstance(value, int):
        # Reject bool (subclass of int) and non-ints; do not accept float.
        try:
            if isinstance(value, float):
                raise TypeError
            coerced = int(value)
        except (TypeError, ValueError) as exc:
            raise BabelRadioError(
                ErrorCode.PROTOCOL_INVALID,
                f"{name} must be an integer",
                details={"name": name, "value": repr(value)},
            ) from exc
        value = coerced
    if value < 0:
        raise BabelRadioError(
            ErrorCode.PROTOCOL_INVALID,
            f"{name} must be non-negative",
            details={"name": name, "value": value},
        )
    return int(value)


class ProtocolAdapter(ABC):
    """Pluggable protocol adapter.

    Adapters translate between application messages and BabelRadio frames
    without coupling the core to PHY or hardware backends.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        ...

    @abstractmethod
    def encode(self, message: Any, *, sequence: int = 0, timestamp_ns: int = 0) -> Frame:
        """Encode an application message into a Frame."""

    @abstractmethod
    def decode(self, frame: Frame) -> Any:
        """Decode a Frame into an application message."""

    def validate_frame(self, frame: Frame) -> None:
        """Shared structural checks used by concrete adapters."""
        if len(frame.payload) != frame.header.length:
            raise BabelRadioError(
                ErrorCode.PROTOCOL_INVALID,
                "payload length does not match header",
                details={
                    "payload_len": len(frame.payload),
                    "header_length": frame.header.length,
                },
            )


class PassthroughAdapter(ProtocolAdapter):
    """Identity adapter: message is raw bytes payload."""

    @property
    def name(self) -> str:
        return "passthrough"

    def encode(self, message: Any, *, sequence: int = 0, timestamp_ns: int = 0) -> Frame:
        if not isinstance(message, (bytes, bytearray)):
            raise BabelRadioError(
                ErrorCode.PROTOCOL_INVALID,
                "PassthroughAdapter expects bytes",
                details={"type": type(message).__name__},
            )
        sequence = _require_nonneg_int("sequence", sequence)
        timestamp_ns = _require_nonneg_int("timestamp_ns", timestamp_ns)
        payload = bytes(message)
        header = FrameHeader(
            sequence=sequence,
            timestamp_ns=TimestampNs(timestamp_ns),
            length=len(payload),
        )
        frame = Frame(header=header, payload=payload)
        self.validate_frame(frame)
        return frame

    def decode(self, frame: Frame) -> bytes:
        self.validate_frame(frame)
        return frame.payload


class BinaryMessageAdapter(ProtocolAdapter):
    """Structured binary messages: type (u16) + length (u32) + body.

    Deterministic encode/decode. Preserves sequence and timestamps supplied
    by the caller (link layer owns those fields).
    """

    @property
    def name(self) -> str:
        return "binary_message"

    def encode(self, message: Any, *, sequence: int = 0, timestamp_ns: int = 0) -> Frame:
        if not isinstance(message, dict):
            raise BabelRadioError(
                ErrorCode.PROTOCOL_INVALID,
                "BinaryMessageAdapter expects dict with 'type' and 'body'",
                details={"type": type(message).__name__},
            )
        if "type" not in message or "body" not in message:
            raise BabelRadioError(
                ErrorCode.PROTOCOL_INVALID,
                "message must contain 'type' and 'body'",
                details={"keys": sorted(message.keys())},
            )
        sequence = _require_nonneg_int("sequence", sequence)
        timestamp_ns = _require_nonneg_int("timestamp_ns", timestamp_ns)
        try:
            msg_type = int(message["type"])
        except (TypeError, ValueError) as exc:
            raise BabelRadioError(
                ErrorCode.PROTOCOL_INVALID,
                "message type must be an integer",
                details={"type": repr(message["type"])},
            ) from exc
        if isinstance(message["type"], bool):
            raise BabelRadioError(
                ErrorCode.PROTOCOL_INVALID,
                "message type must be an integer",
                details={"type": repr(message["type"])},
            )
        body = message["body"]
        if not isinstance(body, (bytes, bytearray)):
            raise BabelRadioError(
                ErrorCode.PROTOCOL_INVALID,
                "message body must be bytes",
                details={"type": type(body).__name__},
            )
        body_b = bytes(body)
        if msg_type < 0 or msg_type > 0xFFFF:
            raise BabelRadioError(
                ErrorCode.PROTOCOL_INVALID,
                "type must fit in u16",
                details={"type": msg_type},
            )
        if len(body_b) > 0xFFFFFFFF:
            raise BabelRadioError(
                ErrorCode.PROTOCOL_INVALID,
                "body too large",
                details={"length": len(body_b)},
            )
        payload = msg_type.to_bytes(2, "big") + len(body_b).to_bytes(4, "big") + body_b
        header = FrameHeader(
            sequence=sequence,
            timestamp_ns=TimestampNs(timestamp_ns),
            length=len(payload),
        )
        frame = Frame(header=header, payload=payload)
        self.validate_frame(frame)
        return frame

    def decode(self, frame: Frame) -> dict[str, Any]:
        self.validate_frame(frame)
        payload = frame.payload
        if len(payload) < 6:
            raise BabelRadioError(
                ErrorCode.PROTOCOL_INVALID,
                "binary message too short",
                details={"length": len(payload)},
            )
        msg_type = int.from_bytes(payload[0:2], "big")
        length = int.from_bytes(payload[2:6], "big")
        body = payload[6:]
        if len(body) != length:
            raise BabelRadioError(
                ErrorCode.PROTOCOL_INVALID,
                "declared body length does not match payload",
                details={"declared": length, "actual": len(body)},
            )
        return {
            "type": msg_type,
            "body": body,
            "sequence": frame.sequence,
            "timestamp_ns": int(frame.timestamp_ns),
        }


__all__ = [
    "ProtocolAdapter",
    "PassthroughAdapter",
    "BinaryMessageAdapter",
]
