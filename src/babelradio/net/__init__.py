"""babelradio-net — network interface and packet transport abstractions."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from babelradio.core.frame import Frame


@dataclass(frozen=True, slots=True)
class Packet:
    """Network-layer packet abstraction."""

    src: str
    dst: str
    payload: bytes
    hop_limit: int = 64


class NetworkInterface(ABC):
    """Abstract network interface over BabelRadio frames."""

    @abstractmethod
    def send(self, packet: Packet) -> None:
        ...

    @abstractmethod
    def recv(self) -> Packet | None:
        ...


class FrameNetworkInterface(NetworkInterface):
    """Simple mapping of Packet ↔ Frame for simulation / early adapters."""

    def __init__(self) -> None:
        self._outbound: list[Frame] = []
        self._inbound: list[Packet] = []

    def send(self, packet: Packet) -> None:
        from babelradio.core.frame import FrameHeader
        from babelradio.core.types import TimestampNs

        # Encode address headers in metadata; payload is opaque.
        meta = {"src": packet.src, "dst": packet.dst, "hop_limit": packet.hop_limit}
        header = FrameHeader(
            sequence=0,
            timestamp_ns=TimestampNs(0),
            length=len(packet.payload),
        )
        frame = Frame(header=header, payload=packet.payload, metadata=meta)
        self._outbound.append(frame)

    def recv(self) -> Packet | None:
        if not self._inbound:
            return None
        return self._inbound.pop(0)

    def inject_frame(self, frame: Frame) -> None:
        """Convert an inbound frame into a Packet."""
        src = str(frame.metadata.get("src", ""))
        dst = str(frame.metadata.get("dst", ""))
        hop = int(frame.metadata.get("hop_limit", 64))
        self._inbound.append(Packet(src=src, dst=dst, payload=frame.payload, hop_limit=hop))

    def pop_outbound_frame(self) -> Frame | None:
        if not self._outbound:
            return None
        return self._outbound.pop(0)


__all__ = ["Packet", "NetworkInterface", "FrameNetworkInterface"]
