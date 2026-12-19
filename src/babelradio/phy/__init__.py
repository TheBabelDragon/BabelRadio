"""babelradio-phy — modulation, demodulation, symbol and sample abstractions."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Sequence


class SampleFormat(str, Enum):
    """Canonical sample formats."""

    COMPLEX_F32 = "complex_f32"  # interleaved I/Q float32
    COMPLEX_F64 = "complex_f64"
    REAL_F32 = "real_f32"
    REAL_I16 = "real_i16"
    BYTES = "bytes"  # opaque byte stream (e.g. already-demodulated)


@dataclass(frozen=True, slots=True)
class SampleBuffer:
    """Canonical sample representation.

    For v0.1 the buffer is a thin carrier. Real modulation backends will
    produce and consume these without coupling the core to a specific PHY.
    """

    data: bytes
    format: SampleFormat
    sample_rate_hz: float
    num_samples: int
    metadata: dict = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.metadata is None:
            object.__setattr__(self, "metadata", {})
        if self.num_samples < 0:
            raise ValueError("num_samples must be non-negative")
        if self.sample_rate_hz <= 0:
            raise ValueError("sample_rate_hz must be positive")


class Modulator:
    """Interface for symbol → sample modulation (placeholder for future PHYs)."""

    def modulate(self, symbols: Sequence[int]) -> SampleBuffer:
        raise NotImplementedError("no concrete PHY modulator in v0.1")


class Demodulator:
    """Interface for sample → symbol demodulation."""

    def demodulate(self, samples: SampleBuffer) -> list[int]:
        raise NotImplementedError("no concrete PHY demodulator in v0.1")


__all__ = [
    "SampleFormat",
    "SampleBuffer",
    "Modulator",
    "Demodulator",
]
