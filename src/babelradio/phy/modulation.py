"""BPSK and QPSK modulators / demodulators (complex baseband IQ)."""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from collections.abc import Sequence

from babelradio.core.errors import BabelRadioError, ErrorCode
from babelradio.core.types import TimestampNs
from babelradio.phy.bits import bits_to_bytes, bits_to_symbols, bytes_to_bits, symbols_to_bits
from babelradio.phy.samples import SampleBlock

# BPSK: bit 0 -> +1+0j, bit 1 -> -1+0j
BPSK_CONSTELLATION: dict[int, complex] = {
    0: complex(1.0, 0.0),
    1: complex(-1.0, 0.0),
}

# QPSK Gray-coded constellation:
#   00 -> (+1/sqrt(2), +1/sqrt(2))
#   01 -> (-1/sqrt(2), +1/sqrt(2))
#   11 -> (-1/sqrt(2), -1/sqrt(2))
#   10 -> (+1/sqrt(2), -1/sqrt(2))
_INV_SQRT2 = 1.0 / math.sqrt(2.0)
QPSK_CONSTELLATION: dict[int, complex] = {
    0b00: complex(_INV_SQRT2, _INV_SQRT2),
    0b01: complex(-_INV_SQRT2, _INV_SQRT2),
    0b11: complex(-_INV_SQRT2, -_INV_SQRT2),
    0b10: complex(_INV_SQRT2, -_INV_SQRT2),
}


def _nearest_symbol(point: complex, constellation: dict[int, complex]) -> int:
    best_sym = 0
    best_dist = float("inf")
    for sym, ref in constellation.items():
        d = abs(point - ref)
        if d < best_dist:
            best_dist = d
            best_sym = sym
    return best_sym


class DigitalModulator(ABC):
    """Bit/byte -> complex IQ sample block."""

    bits_per_symbol: int
    constellation: dict[int, complex]

    @abstractmethod
    def modulate_bits(
        self,
        bits: list[int],
        sample_rate_hz: float,
        *,
        timestamp_ns: TimestampNs | None = None,
        channel_id: str = "0",
        samples_per_symbol: int = 1,
    ) -> SampleBlock:
        ...

    def modulate_bytes(
        self,
        data: bytes,
        sample_rate_hz: float,
        *,
        timestamp_ns: TimestampNs | None = None,
        channel_id: str = "0",
        samples_per_symbol: int = 1,
    ) -> SampleBlock:
        return self.modulate_bits(
            bytes_to_bits(data),
            sample_rate_hz,
            timestamp_ns=timestamp_ns,
            channel_id=channel_id,
            samples_per_symbol=samples_per_symbol,
        )


class DigitalDemodulator(ABC):
    """Complex IQ sample block -> bits/bytes."""

    bits_per_symbol: int
    constellation: dict[int, complex]

    @abstractmethod
    def demodulate_bits(
        self,
        block: SampleBlock,
        *,
        samples_per_symbol: int = 1,
        expected_bits: int | None = None,
    ) -> list[int]:
        ...

    def demodulate_bytes(
        self,
        block: SampleBlock,
        *,
        samples_per_symbol: int = 1,
        expected_bytes: int | None = None,
        strict_alignment: bool = True,
    ) -> bytes:
        expected_bits = expected_bytes * 8 if expected_bytes is not None else None
        bits = self.demodulate_bits(
            block,
            samples_per_symbol=samples_per_symbol,
            expected_bits=expected_bits,
        )
        return bits_to_bytes(bits, strict=strict_alignment)


def _modulate(
    bits: list[int],
    constellation: dict[int, complex],
    bits_per_symbol: int,
    sample_rate_hz: float,
    *,
    timestamp_ns: TimestampNs,
    channel_id: str,
    samples_per_symbol: int,
) -> SampleBlock:
    if not isinstance(samples_per_symbol, int) or samples_per_symbol < 1:
        raise BabelRadioError(
            ErrorCode.CONFIG_INVALID,
            "samples_per_symbol must be a positive integer",
            details={"samples_per_symbol": samples_per_symbol},
        )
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
    symbols = bits_to_symbols(bits, bits_per_symbol)
    iq: list[complex] = []
    for sym in symbols:
        point = constellation[sym]
        for _ in range(samples_per_symbol):
            iq.append(point)
    return SampleBlock.from_sequence(
        iq,
        sample_rate_hz,
        timestamp_ns=timestamp_ns,
        channel_id=channel_id,
        metadata={
            "modulation": f"{bits_per_symbol}psk",
            "bits_per_symbol": bits_per_symbol,
            "samples_per_symbol": samples_per_symbol,
            "num_symbols": len(symbols),
            "num_bits": len(bits),
        },
    )


def _demodulate(
    block: SampleBlock,
    constellation: dict[int, complex],
    bits_per_symbol: int,
    *,
    samples_per_symbol: int,
    expected_bits: int | None,
) -> list[int]:
    if not isinstance(samples_per_symbol, int) or samples_per_symbol < 1:
        raise BabelRadioError(
            ErrorCode.CONFIG_INVALID,
            "samples_per_symbol must be a positive integer",
            details={"samples_per_symbol": samples_per_symbol},
        )
    n = block.num_samples
    if n == 0:
        if expected_bits is not None and expected_bits != 0:
            raise BabelRadioError(
                ErrorCode.DEMOD_FAILED,
                "empty sample block but expected_bits > 0",
                details={"expected_bits": expected_bits},
            )
        return []
    if n % samples_per_symbol != 0:
        raise BabelRadioError(
            ErrorCode.INCOMPLETE_SYMBOL,
            f"sample count {n} not divisible by samples_per_symbol={samples_per_symbol}",
            details={"num_samples": n, "samples_per_symbol": samples_per_symbol},
        )
    num_symbols = n // samples_per_symbol
    symbols: list[int] = []
    for i in range(num_symbols):
        start = i * samples_per_symbol
        chunk = block.samples[start : start + samples_per_symbol]
        avg = sum(chunk, complex(0.0)) / samples_per_symbol
        symbols.append(_nearest_symbol(avg, constellation))
    bits = symbols_to_bits(symbols, bits_per_symbol)
    if expected_bits is not None and len(bits) != expected_bits:
        # Strict: reject both shortfall and excess (no silent truncation).
        raise BabelRadioError(
            ErrorCode.DEMOD_FAILED,
            f"recovered {len(bits)} bits, expected {expected_bits}",
            details={"recovered": len(bits), "expected": expected_bits},
        )
    return bits


class BPSKModulator(DigitalModulator):
    bits_per_symbol = 1
    constellation = BPSK_CONSTELLATION

    def modulate_bits(
        self,
        bits: list[int],
        sample_rate_hz: float,
        *,
        timestamp_ns: TimestampNs | None = None,
        channel_id: str = "0",
        samples_per_symbol: int = 1,
    ) -> SampleBlock:
        ts = timestamp_ns if timestamp_ns is not None else TimestampNs(0)
        block = _modulate(
            bits,
            self.constellation,
            self.bits_per_symbol,
            sample_rate_hz,
            timestamp_ns=ts,
            channel_id=channel_id,
            samples_per_symbol=samples_per_symbol,
        )
        meta = dict(block.metadata)
        meta["modulation"] = "bpsk"
        return SampleBlock(
            samples=block.samples,
            sample_rate_hz=block.sample_rate_hz,
            timestamp_ns=block.timestamp_ns,
            channel_id=block.channel_id,
            metadata=meta,
        )


class BPSKDemodulator(DigitalDemodulator):
    bits_per_symbol = 1
    constellation = BPSK_CONSTELLATION

    def demodulate_bits(
        self,
        block: SampleBlock,
        *,
        samples_per_symbol: int = 1,
        expected_bits: int | None = None,
    ) -> list[int]:
        return _demodulate(
            block,
            self.constellation,
            self.bits_per_symbol,
            samples_per_symbol=samples_per_symbol,
            expected_bits=expected_bits,
        )


class QPSKModulator(DigitalModulator):
    """QPSK with documented Gray-coded constellation."""

    bits_per_symbol = 2
    constellation = QPSK_CONSTELLATION

    def modulate_bits(
        self,
        bits: list[int],
        sample_rate_hz: float,
        *,
        timestamp_ns: TimestampNs | None = None,
        channel_id: str = "0",
        samples_per_symbol: int = 1,
    ) -> SampleBlock:
        ts = timestamp_ns if timestamp_ns is not None else TimestampNs(0)
        block = _modulate(
            bits,
            self.constellation,
            self.bits_per_symbol,
            sample_rate_hz,
            timestamp_ns=ts,
            channel_id=channel_id,
            samples_per_symbol=samples_per_symbol,
        )
        meta = dict(block.metadata)
        meta["modulation"] = "qpsk"
        meta["constellation"] = "gray"
        return SampleBlock(
            samples=block.samples,
            sample_rate_hz=block.sample_rate_hz,
            timestamp_ns=block.timestamp_ns,
            channel_id=block.channel_id,
            metadata=meta,
        )


class QPSKDemodulator(DigitalDemodulator):
    bits_per_symbol = 2
    constellation = QPSK_CONSTELLATION

    def demodulate_bits(
        self,
        block: SampleBlock,
        *,
        samples_per_symbol: int = 1,
        expected_bits: int | None = None,
    ) -> list[int]:
        return _demodulate(
            block,
            self.constellation,
            self.bits_per_symbol,
            samples_per_symbol=samples_per_symbol,
            expected_bits=expected_bits,
        )


class Modulator:
    """Deprecated: use BPSKModulator / QPSKModulator."""

    def modulate(self, symbols: Sequence[int]) -> SampleBlock:
        raise NotImplementedError("use BPSKModulator or QPSKModulator")


class Demodulator:
    """Deprecated: use BPSKDemodulator / QPSKDemodulator."""

    def demodulate(self, samples: SampleBlock) -> list[int]:
        raise NotImplementedError("use BPSKDemodulator or QPSKDemodulator")
