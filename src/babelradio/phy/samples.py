"""Immutable validated sample blocks for complex baseband IQ."""

from __future__ import annotations

import math
import struct
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from babelradio.core.errors import BabelRadioError, ErrorCode
from babelradio.core.types import TimestampNs, freeze_metadata


class SampleFormat(str, Enum):
    """Canonical sample formats."""

    COMPLEX_F64 = "complex_f64"  # interleaved I,Q as float64 pairs
    COMPLEX_F32 = "complex_f32"
    REAL_F32 = "real_f32"
    REAL_I16 = "real_i16"
    BYTES = "bytes"


def _normalize_and_validate_samples(samples: Sequence[Any]) -> tuple[complex, ...]:
    """Convert accepted numerics to complex and reject NaN/inf/unsupported types.

    Always returns a fresh tuple so a caller-owned list cannot remain as the
    SampleBlock storage.
    """
    out: list[complex] = []
    for i, s in enumerate(samples):
        if isinstance(s, complex):
            c = s
        elif isinstance(s, (int, float)):
            c = complex(s)
        else:
            raise BabelRadioError(
                ErrorCode.INVALID_SAMPLE,
                f"sample {i} is not numeric",
                details={"index": i, "type": type(s).__name__},
            )
        if not (math.isfinite(c.real) and math.isfinite(c.imag)):
            raise BabelRadioError(
                ErrorCode.INVALID_SAMPLE,
                f"sample {i} contains NaN or infinity",
                details={"index": i, "real": c.real, "imag": c.imag},
            )
        out.append(c)
    return tuple(out)


@dataclass(frozen=True, slots=True)
class SampleBlock:
    """Immutable, validated block of complex baseband IQ samples.

    Samples are stored as a tuple of complex numbers (I + jQ).
    sample_rate_hz, timestamp_ns, and channel_id are explicit metadata.
    ``metadata`` is recursively frozen (MappingProxyType / tuples) so callers
    cannot mutate nested structures through the returned reference.
    """

    samples: tuple[complex, ...]
    sample_rate_hz: float
    timestamp_ns: TimestampNs = TimestampNs(0)
    channel_id: str = "0"
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        rate = self.sample_rate_hz
        if not isinstance(rate, (int, float)) or not math.isfinite(rate) or rate <= 0:
            raise BabelRadioError(
                ErrorCode.INVALID_SAMPLE_RATE,
                "sample_rate_hz must be a finite positive number",
                details={"sample_rate_hz": rate},
            )
        # Normalize every element, validate NaN/inf, and replace any mutable
        # sequence (e.g. list) with a fresh immutable tuple.
        normalized = _normalize_and_validate_samples(self.samples)
        object.__setattr__(self, "samples", normalized)
        # Recursive freeze: input isolation + returned-reference immutability.
        object.__setattr__(self, "metadata", freeze_metadata(dict(self.metadata)))

    @property
    def num_samples(self) -> int:
        return len(self.samples)

    @classmethod
    def from_sequence(
        cls,
        samples: Sequence[complex | float | int],
        sample_rate_hz: float,
        *,
        timestamp_ns: TimestampNs = TimestampNs(0),
        channel_id: str = "0",
        metadata: Mapping[str, Any] | None = None,
    ) -> SampleBlock:
        return cls(
            samples=_normalize_and_validate_samples(samples),
            sample_rate_hz=sample_rate_hz,
            timestamp_ns=timestamp_ns,
            channel_id=channel_id,
            metadata=dict(metadata or {}),
        )

    def to_interleaved_f64(self) -> bytes:
        """Serialize as little-endian interleaved I,Q float64 pairs."""
        parts: list[bytes] = []
        for s in self.samples:
            parts.append(struct.pack("<dd", s.real, s.imag))
        return b"".join(parts)

    @classmethod
    def from_interleaved_f64(
        cls,
        data: bytes,
        sample_rate_hz: float,
        *,
        timestamp_ns: TimestampNs = TimestampNs(0),
        channel_id: str = "0",
        metadata: Mapping[str, Any] | None = None,
    ) -> SampleBlock:
        if len(data) % 16 != 0:
            raise BabelRadioError(
                ErrorCode.INVALID_SAMPLE,
                "interleaved f64 data length must be a multiple of 16",
                details={"length": len(data)},
            )
        n = len(data) // 16
        samples: list[complex] = []
        for i in range(n):
            re, im = struct.unpack_from("<dd", data, i * 16)
            samples.append(complex(re, im))
        return cls(
            samples=tuple(samples),
            sample_rate_hz=sample_rate_hz,
            timestamp_ns=timestamp_ns,
            channel_id=channel_id,
            metadata=dict(metadata or {}),
        )

    def scale(self, gain: float) -> SampleBlock:
        """Return a new block with samples multiplied by gain."""
        if not isinstance(gain, (int, float)) or not math.isfinite(gain):
            raise BabelRadioError(
                ErrorCode.INVALID_SAMPLE,
                "gain must be a finite number",
                details={"gain": gain},
            )
        return SampleBlock(
            samples=tuple(s * gain for s in self.samples),
            sample_rate_hz=self.sample_rate_hz,
            timestamp_ns=self.timestamp_ns,
            channel_id=self.channel_id,
            metadata=dict(self.metadata),
        )


@dataclass(frozen=True, slots=True)
class SampleBuffer:
    """Legacy thin carrier kept for v0.1 compatibility."""

    data: bytes
    format: SampleFormat
    sample_rate_hz: float
    num_samples: int
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.num_samples < 0:
            raise ValueError("num_samples must be non-negative")
        rate = self.sample_rate_hz
        if not isinstance(rate, (int, float)) or not math.isfinite(rate) or rate <= 0:
            raise BabelRadioError(
                ErrorCode.INVALID_SAMPLE_RATE,
                "sample_rate_hz must be a finite positive number",
                details={"sample_rate_hz": rate},
            )
        object.__setattr__(self, "metadata", freeze_metadata(dict(self.metadata)))
