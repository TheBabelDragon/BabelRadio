"""babelradio-protocol — pluggable protocol adapters."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from babelradio.core.frame import Frame


class ProtocolAdapter(ABC):
    """Pluggable protocol adapter.

    Adapters translate between application messages and BabelRadio frames.
    Concrete adapters (e.g. future LoRa, research framing, optical) implement
    this interface without coupling the core to any specific protocol.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        ...

    @abstractmethod
    def encode(self, message: Any) -> Frame:
        """Encode an application message into a Frame."""

    @abstractmethod
    def decode(self, frame: Frame) -> Any:
        """Decode a Frame into an application message."""


class PassthroughAdapter(ProtocolAdapter):
    """Identity adapter: message is raw bytes payload."""

    @property
    def name(self) -> str:
        return "passthrough"

    def encode(self, message: Any) -> Frame:
        from babelradio.core.frame import FrameHeader
        from babelradio.core.types import TimestampNs

        if not isinstance(message, (bytes, bytearray)):
            raise TypeError("PassthroughAdapter expects bytes")
        payload = bytes(message)
        header = FrameHeader(
            sequence=0,
            timestamp_ns=TimestampNs(0),
            length=len(payload),
        )
        return Frame(header=header, payload=payload)

    def decode(self, frame: Frame) -> bytes:
        return frame.payload


__all__ = ["ProtocolAdapter", "PassthroughAdapter"]
