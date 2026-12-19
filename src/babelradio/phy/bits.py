"""Bit and symbol conversion for digital baseband."""

from __future__ import annotations

from babelradio.core.errors import BabelRadioError, ErrorCode


def bytes_to_bits(data: bytes) -> list[int]:
    """Convert bytes to a list of bits (MSB first within each byte)."""
    bits: list[int] = []
    for byte in data:
        for i in range(7, -1, -1):
            bits.append((byte >> i) & 1)
    return bits


def bits_to_bytes(bits: list[int], *, strict: bool = True) -> bytes:
    """Pack bits (MSB first) into bytes.

    If len(bits) is not a multiple of 8:
      - strict=True  -> raise BIT_ALIGNMENT
      - strict=False -> zero-pad the final partial byte
    """
    if any(b not in (0, 1) for b in bits):
        raise BabelRadioError(
            ErrorCode.INVALID_SAMPLE,
            "bits must be 0 or 1",
            details={"bad": [b for b in bits if b not in (0, 1)][:8]},
        )
    if strict and len(bits) % 8 != 0:
        raise BabelRadioError(
            ErrorCode.BIT_ALIGNMENT,
            f"bit length {len(bits)} is not a multiple of 8",
            details={"length": len(bits)},
        )
    padded = list(bits)
    if len(padded) % 8 != 0:
        padded.extend([0] * (8 - len(padded) % 8))
    out = bytearray()
    for i in range(0, len(padded), 8):
        byte = 0
        for b in padded[i : i + 8]:
            byte = (byte << 1) | b
        out.append(byte)
    return bytes(out)


def bits_to_symbols(bits: list[int], bits_per_symbol: int) -> list[int]:
    """Group bits into integer symbols (MSB of group is highest bit of symbol).

    Incomplete trailing groups raise INCOMPLETE_SYMBOL.
    """
    if bits_per_symbol < 1:
        raise BabelRadioError(
            ErrorCode.CONFIG_INVALID,
            "bits_per_symbol must be >= 1",
            details={"bits_per_symbol": bits_per_symbol},
        )
    if len(bits) % bits_per_symbol != 0:
        raise BabelRadioError(
            ErrorCode.INCOMPLETE_SYMBOL,
            f"bit length {len(bits)} not divisible by bits_per_symbol={bits_per_symbol}",
            details={"length": len(bits), "bits_per_symbol": bits_per_symbol},
        )
    if any(b not in (0, 1) for b in bits):
        raise BabelRadioError(
            ErrorCode.INVALID_SAMPLE,
            "bits must be 0 or 1",
        )
    symbols: list[int] = []
    for i in range(0, len(bits), bits_per_symbol):
        sym = 0
        for b in bits[i : i + bits_per_symbol]:
            sym = (sym << 1) | b
        symbols.append(sym)
    return symbols


def symbols_to_bits(symbols: list[int], bits_per_symbol: int) -> list[int]:
    """Expand integer symbols into bits (MSB first)."""
    if bits_per_symbol < 1:
        raise BabelRadioError(
            ErrorCode.CONFIG_INVALID,
            "bits_per_symbol must be >= 1",
            details={"bits_per_symbol": bits_per_symbol},
        )
    max_sym = (1 << bits_per_symbol) - 1
    bits: list[int] = []
    for s in symbols:
        if s < 0 or s > max_sym:
            raise BabelRadioError(
                ErrorCode.INVALID_SAMPLE,
                f"symbol {s} out of range for bits_per_symbol={bits_per_symbol}",
                details={"symbol": s, "max": max_sym},
            )
        for i in range(bits_per_symbol - 1, -1, -1):
            bits.append((s >> i) & 1)
    return bits
