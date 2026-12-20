"""Device-independent radio backend interface and simulated implementation."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator
from typing import Any

from babelradio.core.errors import BabelRadioError, ErrorCode
from babelradio.core.frame import Frame, FrameHeader
from babelradio.core.lifecycle import BackendState, Lifecycle
from babelradio.core.types import BackendInfo, Capability, TimestampNs
from babelradio.phy.samples import SampleBlock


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
        while self.state != BackendState.UNINITIALIZED:
            if self.state in (BackendState.FAULTED, BackendState.STOPPED, BackendState.CONFIGURED):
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

    def transmit_samples(self, block: SampleBlock) -> None:
        """Transmit a complex IQ sample block.

        Requires RUNNING, STREAM_TRANSMIT capability, and
        arm(authorize_transmit=True) — same gate as frame transmit.
        """
        self._lifecycle.require(BackendState.RUNNING)
        if not self._transmit_authorized:
            raise BabelRadioError(
                ErrorCode.TRANSMIT_NOT_AUTHORIZED,
                "sample transmit not authorized; call arm(authorize_transmit=True)",
            )
        if Capability.STREAM_TRANSMIT not in self.info().capabilities:
            raise BabelRadioError(
                ErrorCode.CAPABILITY_MISSING,
                "backend lacks STREAM_TRANSMIT capability",
            )
        self._do_transmit_samples(block)

    def receive_samples(
        self,
        num_samples: int,
        *,
        timeout_s: float | None = None,
    ) -> SampleBlock | None:
        """Receive up to ``num_samples`` complex IQ samples.

        Returns None on timeout/no data when the backend supports non-blocking
        reads. Requires RUNNING and STREAM_RECEIVE capability.
        """
        self._lifecycle.require(BackendState.RUNNING)
        if Capability.STREAM_RECEIVE not in self.info().capabilities:
            raise BabelRadioError(
                ErrorCode.CAPABILITY_MISSING,
                "backend lacks STREAM_RECEIVE capability",
            )
        if not isinstance(num_samples, int) or isinstance(num_samples, bool) or num_samples < 1:
            raise BabelRadioError(
                ErrorCode.CONFIG_INVALID,
                "num_samples must be a positive integer",
                details={"num_samples": num_samples},
            )
        return self._do_receive_samples(num_samples, timeout_s=timeout_s)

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

    def _do_transmit_samples(self, block: SampleBlock) -> None:
        raise BabelRadioError(
            ErrorCode.NOT_IMPLEMENTED,
            "sample transmit not implemented by this backend",
        )

    def _do_receive_samples(
        self,
        num_samples: int,
        *,
        timeout_s: float | None = None,
    ) -> SampleBlock | None:
        raise BabelRadioError(
            ErrorCode.NOT_IMPLEMENTED,
            "sample receive not implemented by this backend",
        )


class SimulatedBackend(RadioBackend):
    """Deterministic, hardware-independent simulated radio.

    Frames transmitted are immediately available for receive in FIFO order.
    Timestamps and sequences are assigned deterministically when not supplied.
    """

    def __init__(self, *, start_timestamp_ns: int = 0, start_sequence: int = 0) -> None:
        super().__init__()
        self._tx_queue: list[Frame] = []
        self._rx_queue: list[Frame] = []
        self._tx_sample_queue: list[SampleBlock] = []
        self._rx_sample_queue: list[SampleBlock] = []
        self._sample_rate_hz: float = 1_000_000.0
        self._clock_ns = start_timestamp_ns
        self._next_sequence = start_sequence
        self._tick_ns = 1000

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
                    Capability.STREAM_RECEIVE,
                    Capability.STREAM_TRANSMIT,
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
        if "sample_rate_hz" in kwargs:
            rate = kwargs["sample_rate_hz"]
            if not isinstance(rate, (int, float)) or isinstance(rate, bool) or rate <= 0:
                raise BabelRadioError(
                    ErrorCode.CONFIG_INVALID,
                    "sample_rate_hz must be a positive number",
                    details={"sample_rate_hz": rate},
                )
            self._sample_rate_hz = float(rate)

    def _on_reset(self) -> None:
        self._tx_queue.clear()
        self._rx_queue.clear()
        self._tx_sample_queue.clear()
        self._rx_sample_queue.clear()

    def _advance_clock(self) -> TimestampNs:
        self._clock_ns += self._tick_ns
        return TimestampNs(self._clock_ns)

    def _allocate_sequence(self) -> int:
        seq = self._next_sequence
        self._next_sequence += 1
        return seq

    def _do_transmit(self, frame: Frame) -> None:
        self._tx_queue.append(frame)
        self._rx_queue.append(frame)

    def _do_receive(self) -> Frame | None:
        if not self._rx_queue:
            return None
        return self._rx_queue.pop(0)

    def inject(self, payload: bytes, *, metadata: dict[str, Any] | None = None) -> Frame:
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

    def make_frame(self, payload: bytes, *, metadata: dict[str, Any] | None = None) -> Frame:
        """Create a frame with deterministic sequence and timestamp (does not queue)."""
        seq = self._allocate_sequence()
        ts = self._advance_clock()
        header = FrameHeader(sequence=seq, timestamp_ns=ts, length=len(payload))
        return Frame(header=header, payload=payload, metadata=metadata or {})

    def _do_transmit_samples(self, block: SampleBlock) -> None:
        self._tx_sample_queue.append(block)
        self._rx_sample_queue.append(block)

    def _do_receive_samples(
        self,
        num_samples: int,
        *,
        timeout_s: float | None = None,
    ) -> SampleBlock | None:
        if not self._rx_sample_queue:
            return None
        block = self._rx_sample_queue.pop(0)
        if block.num_samples > num_samples:
            head = SampleBlock(
                samples=block.samples[:num_samples],
                sample_rate_hz=block.sample_rate_hz,
                timestamp_ns=block.timestamp_ns,
                channel_id=block.channel_id,
                metadata=dict(block.metadata),
            )
            tail = SampleBlock(
                samples=block.samples[num_samples:],
                sample_rate_hz=block.sample_rate_hz,
                timestamp_ns=block.timestamp_ns,
                channel_id=block.channel_id,
                metadata=dict(block.metadata),
            )
            self._rx_sample_queue.insert(0, tail)
            return head
        return block

    def inject_samples(self, block: SampleBlock) -> SampleBlock:
        """Inject an IQ block into the RX sample path (tests / replay)."""
        self._lifecycle.require(BackendState.RUNNING)
        self._rx_sample_queue.append(block)
        return block
