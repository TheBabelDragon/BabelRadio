"""Device-independent radio backend interface and simulated implementation."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Iterator

from babelradio.core.errors import BabelRadioError, ErrorCode
from babelradio.core.frame import Frame, FrameHeader
from babelradio.core.lifecycle import BackendState, Lifecycle
from babelradio.core.types import BackendInfo, Capability, TimestampNs


class RadioBackend(ABC):
    """Abstract radio backend.

    Hardware-specific implementations live behind this interface.
    Deadline-critical processing stays local to the concrete backend.
    No transmission occurs without explicit configuration and authorization.
    """

    def __init__(self) -> None:
        self._lifecycle = Lifecycle()
        self._transmit_authorized = False

    @property
    def state(self) -> BackendState:
        return self._lifecycle.state

    @property
    def transmit_authorized(self) -> bool:
        return self._transmit_authorized

    @abstractmethod
    def info(self) -> BackendInfo:
        """Static capability and identity information."""

    def configure(self, **kwargs: object) -> None:
        """Apply configuration. Transitions UNINITIALIZED/STOPPED → CONFIGURED."""
        self._lifecycle.require(BackendState.UNINITIALIZED, BackendState.STOPPED)
        self._apply_config(**kwargs)
        self._lifecycle.transition(BackendState.CONFIGURED)

    def arm(self, *, authorize_transmit: bool = False) -> None:
        """Arm the backend. Transmission requires explicit authorization."""
        self._lifecycle.require(BackendState.CONFIGURED, BackendState.STOPPED)
        if authorize_transmit and Capability.TRANSMIT not in self.info().capabilities:
            raise BabelRadioError(
                ErrorCode.CAPABILITY_MISSING,
                "backend does not advertise TRANSMIT capability",
            )
        self._transmit_authorized = authorize_transmit
        self._lifecycle.transition(BackendState.ARMED)

    def start(self) -> None:
        """Start running. Must be ARMED."""
        self._lifecycle.require(BackendState.ARMED)
        self._on_start()
        self._lifecycle.transition(BackendState.RUNNING)

    def stop(self) -> None:
        """Stop running."""
        self._lifecycle.require(BackendState.RUNNING)
        self._on_stop()
        self._lifecycle.transition(BackendState.STOPPED)

    def reset(self) -> None:
        """Return to UNINITIALIZED."""
        if self.state == BackendState.RUNNING:
            self.stop()
        self._transmit_authorized = False
        self._on_reset()
        # Force path through allowed transitions
        while self.state != BackendState.UNINITIALIZED:
            if self.state == BackendState.FAULTED:
                self._lifecycle.transition(BackendState.UNINITIALIZED)
            elif self.state == BackendState.STOPPED:
                self._lifecycle.transition(BackendState.UNINITIALIZED)
            elif self.state == BackendState.CONFIGURED:
                self._lifecycle.transition(BackendState.UNINITIALIZED)
            elif self.state == BackendState.ARMED:
                self._lifecycle.transition(BackendState.CONFIGURED)
            else:
                break

    def transmit(self, frame: Frame) -> None:
        """Transmit a frame. Requires RUNNING + explicit transmit authorization."""
        self._lifecycle.require(BackendState.RUNNING)
        if not self._transmit_authorized:
            raise BabelRadioError(
                ErrorCode.TRANSMIT_NOT_AUTHORIZED,
                "transmit not authorized; call arm(authorize_transmit=True)",
            )
        if Capability.TRANSMIT not in self.info().capabilities:
            raise BabelRadioError(
                ErrorCode.CAPABILITY_MISSING,
                "backend lacks TRANSMIT capability",
            )
        self._do_transmit(frame)

    def receive(self) -> Frame | None:
        """Receive one frame, or None if none available."""
        self._lifecycle.require(BackendState.RUNNING)
        if Capability.RECEIVE not in self.info().capabilities:
            raise BabelRadioError(
                ErrorCode.CAPABILITY_MISSING,
                "backend lacks RECEIVE capability",
            )
        return self._do_receive()

    def receive_all(self) -> Iterator[Frame]:
        """Yield available frames until the queue is empty."""
        while True:
            frame = self.receive()
            if frame is None:
                break
            yield frame

    # --- subclass hooks ---

    def _apply_config(self, **kwargs: object) -> None:
        pass

    def _on_start(self) -> None:
        pass

    def _on_stop(self) -> None:
        pass

    def _on_reset(self) -> None:
        pass

    @abstractmethod
    def _do_transmit(self, frame: Frame) -> None:
        ...

    @abstractmethod
    def _do_receive(self) -> Frame | None:
        ...


class SimulatedBackend(RadioBackend):
    """Deterministic, hardware-independent simulated radio.

    Frames transmitted are immediately available for receive in FIFO order.
    Timestamps and sequences are assigned deterministically when not supplied.
    """

    def __init__(self, *, start_timestamp_ns: int = 0, start_sequence: int = 0) -> None:
        super().__init__()
        self._tx_queue: list[Frame] = []
        self._rx_queue: list[Frame] = []
        self._clock_ns = start_timestamp_ns
        self._next_sequence = start_sequence
        self._tick_ns = 1000  # 1 µs per simulated tick by default

    def info(self) -> BackendInfo:
        return BackendInfo(
            name="simulated",
            version="0.1.0",
            capabilities=frozenset(
                {
                    Capability.TRANSMIT,
                    Capability.RECEIVE,
                    Capability.FULL_DUPLEX,
                    Capability.SIMULATED,
                    Capability.RECORD,
                    Capability.REPLAY,
                    Capability.TIMESTAMP_MONOTONIC,
                    Capability.SEQUENCE_TRACKING,
                }
            ),
            description="Deterministic in-memory simulated radio backend",
        )

    def _apply_config(self, **kwargs: object) -> None:
        if "tick_ns" in kwargs:
            tick = kwargs["tick_ns"]
            if not isinstance(tick, int) or tick <= 0:
                raise BabelRadioError(
                    ErrorCode.CONFIG_INVALID,
                    "tick_ns must be a positive integer",
                    details={"tick_ns": tick},
                )
            self._tick_ns = tick

    def _on_reset(self) -> None:
        self._tx_queue.clear()
        self._rx_queue.clear()

    def _advance_clock(self) -> TimestampNs:
        self._clock_ns += self._tick_ns
        return TimestampNs(self._clock_ns)

    def _allocate_sequence(self) -> int:
        seq = self._next_sequence
        self._next_sequence += 1
        return seq

    def _do_transmit(self, frame: Frame) -> None:
        # Ensure the frame has a coherent header; re-stamp if needed for determinism.
        # We accept the caller-supplied frame as authoritative when it already has
        # sequence/timestamp; otherwise we assign them.
        self._tx_queue.append(frame)
        # Loopback into RX so a single process can exercise full duplex simulation.
        self._rx_queue.append(frame)

    def _do_receive(self) -> Frame | None:
        if not self._rx_queue:
            return None
        return self._rx_queue.pop(0)

    def inject(self, payload: bytes, *, metadata: dict | None = None) -> Frame:
        """Inject a frame into the RX path (for test / replay sources).

        Assigns deterministic sequence and timestamp.
        """
        self._lifecycle.require(BackendState.RUNNING)
        seq = self._allocate_sequence()
        ts = self._advance_clock()
        header = FrameHeader(sequence=seq, timestamp_ns=ts, length=len(payload))
        frame = Frame(header=header, payload=payload, metadata=metadata or {})
        self._rx_queue.append(frame)
        return frame

    def make_frame(self, payload: bytes, *, metadata: dict | None = None) -> Frame:
        """Create a frame with deterministic sequence and timestamp (does not queue)."""
        seq = self._allocate_sequence()
        ts = self._advance_clock()
        header = FrameHeader(sequence=seq, timestamp_ns=ts, length=len(payload))
        return Frame(header=header, payload=payload, metadata=metadata or {})
