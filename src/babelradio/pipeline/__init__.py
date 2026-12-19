"""End-to-end baseband pipeline: payload -> wire frame -> PHY -> channel -> recovery."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from babelradio.core.errors import BabelRadioError, ErrorCode
from babelradio.core.frame import Frame, FrameHeader
from babelradio.core.types import TimestampNs
from babelradio.core.wire import deserialize_frame, serialize_frame
from babelradio.link import Framer
from babelradio.phy.channel import ChannelConfig, SoftwareChannel
from babelradio.phy.modulation import (
    BPSKDemodulator,
    BPSKModulator,
    DigitalDemodulator,
    DigitalModulator,
    QPSKDemodulator,
    QPSKModulator,
)
from babelradio.phy.samples import SampleBlock


@dataclass(frozen=True, slots=True)
class PipelineResult:
    """Outcome of a full encode -> channel -> decode pass."""

    original_frame: Frame
    recovered_frame: Frame
    tx_samples: SampleBlock
    rx_samples: SampleBlock
    wire_bytes: bytes
    recovered_wire: bytes
    modulation: str
    verified: bool


class BasebandPipeline:
    """Deterministic baseband communications pipeline.

    Payload -> Frame -> wire serialize (CRC-32C) -> modulate -> channel
    -> demodulate -> wire deserialize (CRC verify) -> Frame.

    The receiver reconstructs the frame **exclusively** from recovered bytes.
    Sequence, timestamps, and integrity are carried on the wire — not via a
    side channel from the original Frame object.
    """

    def __init__(
        self,
        *,
        modulation: str = "qpsk",
        sample_rate_hz: float = 1_000_000.0,
        samples_per_symbol: int = 1,
        channel: ChannelConfig | None = None,
    ) -> None:
        if (
            not isinstance(sample_rate_hz, (int, float))
            or not math.isfinite(sample_rate_hz)
            or sample_rate_hz <= 0
        ):
            raise BabelRadioError(
                ErrorCode.INVALID_SAMPLE_RATE,
                "sample_rate_hz must be a finite positive number",
                details={"sample_rate_hz": sample_rate_hz},
            )
        if not isinstance(samples_per_symbol, int) or samples_per_symbol < 1:
            raise BabelRadioError(
                ErrorCode.CONFIG_INVALID,
                "samples_per_symbol must be a positive integer",
                details={"samples_per_symbol": samples_per_symbol},
            )
        self.sample_rate_hz = float(sample_rate_hz)
        self.samples_per_symbol = samples_per_symbol
        self.channel_config = channel or ChannelConfig()
        self.modulation = modulation.lower()
        self._mod: DigitalModulator
        self._demod: DigitalDemodulator
        if self.modulation == "bpsk":
            self._mod = BPSKModulator()
            self._demod = BPSKDemodulator()
        elif self.modulation == "qpsk":
            self._mod = QPSKModulator()
            self._demod = QPSKDemodulator()
        else:
            raise BabelRadioError(
                ErrorCode.CONFIG_INVALID,
                f"unsupported modulation: {modulation}",
                details={"modulation": modulation},
            )
        self._framer = Framer()
        self._seq = 0
        self._clock = 0

    def _next_header(self, payload_len: int) -> FrameHeader:
        self._clock += 1000
        seq = self._seq
        self._seq += 1
        return FrameHeader(
            sequence=seq,
            timestamp_ns=TimestampNs(self._clock),
            length=payload_len,
        )

    def encode_frame(self, payload: bytes, *, metadata: dict[str, Any] | None = None) -> Frame:
        header = self._next_header(len(payload))
        frame = Frame(header=header, payload=payload, metadata=dict(metadata or {}))
        self._framer.validate(frame)
        return frame

    def modulate_wire(self, wire: bytes, *, timestamp_ns: TimestampNs) -> SampleBlock:
        """Modulate serialized wire bytes (not a side-channel Frame)."""
        return self._mod.modulate_bytes(
            wire,
            self.sample_rate_hz,
            timestamp_ns=timestamp_ns,
            channel_id="0",
            samples_per_symbol=self.samples_per_symbol,
        )

    def channel_apply(self, block: SampleBlock) -> SampleBlock:
        return SoftwareChannel(self.channel_config).apply(block)

    def demodulate_wire(self, block: SampleBlock, *, expected_bytes: int) -> bytes:
        try:
            return self._demod.demodulate_bytes(
                block,
                samples_per_symbol=self.samples_per_symbol,
                expected_bytes=expected_bytes,
                strict_alignment=True,
            )
        except BabelRadioError:
            raise
        except Exception as exc:
            raise BabelRadioError(
                ErrorCode.DEMOD_FAILED,
                "demodulation failed",
                cause=exc,
            ) from exc

    def run(
        self,
        payload: bytes,
        *,
        metadata: dict[str, Any] | None = None,
        require_match: bool = True,
    ) -> PipelineResult:
        """Full pipeline with on-wire frame transport and CRC verification."""
        frame = self.encode_frame(payload, metadata=metadata)
        wire = serialize_frame(frame)
        tx = self.modulate_wire(wire, timestamp_ns=frame.timestamp_ns)
        rx = self.channel_apply(tx)
        recovered_wire = self.demodulate_wire(rx, expected_bytes=len(wire))
        # Reconstruct exclusively from recovered bytes — no original Frame fields.
        recovered = deserialize_frame(recovered_wire)
        verified = (
            recovered.sequence == frame.sequence
            and recovered.timestamp_ns == frame.timestamp_ns
            and recovered.payload == frame.payload
            and recovered.header.flags == frame.header.flags
        )
        if require_match and not verified:
            raise BabelRadioError(
                ErrorCode.PIPELINE_CORRUPT,
                "recovered frame does not match original",
                details={
                    "original_hash": frame.content_hash(),
                    "recovered_hash": recovered.content_hash(),
                    "original_seq": frame.sequence,
                    "recovered_seq": recovered.sequence,
                },
            )
        return PipelineResult(
            original_frame=frame,
            recovered_frame=recovered,
            tx_samples=tx,
            rx_samples=rx,
            wire_bytes=wire,
            recovered_wire=recovered_wire,
            modulation=self.modulation,
            verified=verified,
        )


__all__ = ["BasebandPipeline", "PipelineResult"]
