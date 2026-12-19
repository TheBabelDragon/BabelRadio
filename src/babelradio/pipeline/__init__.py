"""End-to-end baseband pipeline: payload -> frame -> PHY -> channel -> recovery."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from babelradio.core.errors import BabelRadioError, ErrorCode
from babelradio.core.frame import Frame, FrameHeader
from babelradio.core.types import TimestampNs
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
    modulation: str
    verified: bool


class BasebandPipeline:
    """Deterministic baseband communications pipeline.

    Payload bytes -> Frame -> modulate -> SoftwareChannel -> demodulate -> Frame.

    Sequence, timestamps, and content hashes are preserved. Corruption that
    changes the recovered payload yields verified=False and raises when
    require_match=True.
    """

    def __init__(
        self,
        *,
        modulation: str = "qpsk",
        sample_rate_hz: float = 1_000_000.0,
        samples_per_symbol: int = 1,
        channel: ChannelConfig | None = None,
    ) -> None:
        self.sample_rate_hz = sample_rate_hz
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
        frame = Frame(header=header, payload=payload, metadata=metadata or {})
        self._framer.validate(frame)
        return frame

    def modulate(self, frame: Frame) -> SampleBlock:
        return self._mod.modulate_bytes(
            frame.payload,
            self.sample_rate_hz,
            timestamp_ns=frame.timestamp_ns,
            channel_id=str(frame.metadata.get("channel_id", "0")),
            samples_per_symbol=self.samples_per_symbol,
        )

    def channel_apply(self, block: SampleBlock) -> SampleBlock:
        return SoftwareChannel(self.channel_config).apply(block)

    def demodulate(self, block: SampleBlock, *, expected_bytes: int) -> bytes:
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

    def recover_frame(self, original: Frame, recovered_payload: bytes) -> Frame:
        header = FrameHeader(
            sequence=original.sequence,
            timestamp_ns=original.timestamp_ns,
            length=len(recovered_payload),
            flags=original.header.flags,
        )
        return Frame(
            header=header,
            payload=recovered_payload,
            metadata=dict(original.metadata),
        )

    def run(
        self,
        payload: bytes,
        *,
        metadata: dict[str, Any] | None = None,
        require_match: bool = True,
    ) -> PipelineResult:
        """Full pipeline: encode -> modulate -> channel -> demodulate -> verify."""
        frame = self.encode_frame(payload, metadata=metadata)
        tx = self.modulate(frame)
        rx = self.channel_apply(tx)
        recovered_payload = self.demodulate(rx, expected_bytes=len(payload))
        recovered = self.recover_frame(frame, recovered_payload)
        verified = recovered.payload == frame.payload
        if require_match and not verified:
            raise BabelRadioError(
                ErrorCode.PIPELINE_CORRUPT,
                "recovered payload does not match original",
                details={
                    "original_hash": frame.content_hash(),
                    "recovered_len": len(recovered_payload),
                    "original_len": len(frame.payload),
                },
            )
        return PipelineResult(
            original_frame=frame,
            recovered_frame=recovered,
            tx_samples=tx,
            rx_samples=rx,
            modulation=self.modulation,
            verified=verified,
        )


__all__ = ["BasebandPipeline", "PipelineResult"]
