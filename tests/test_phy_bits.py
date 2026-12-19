"""Tests for bit/symbol conversion."""

import pytest

from babelradio.core.errors import BabelRadioError, ErrorCode
from babelradio.phy.bits import (
    bits_to_bytes,
    bits_to_symbols,
    bytes_to_bits,
    symbols_to_bits,
)


def test_bytes_bits_roundtrip() -> None:
    data = b"BabelRadio"
    bits = bytes_to_bits(data)
    assert len(bits) == len(data) * 8
    assert bits_to_bytes(bits) == data


def test_empty() -> None:
    assert bytes_to_bits(b"") == []
    assert bits_to_bytes([]) == b""


def test_non_byte_aligned_strict() -> None:
    with pytest.raises(BabelRadioError) as ei:
        bits_to_bytes([1, 0, 1], strict=True)
    assert ei.value.code == ErrorCode.BIT_ALIGNMENT


def test_non_byte_aligned_pad() -> None:
    out = bits_to_bytes([1, 0, 1], strict=False)
    assert len(out) == 1
    assert out[0] == 0b10100000


def test_symbols_bpsk() -> None:
    bits = [0, 1, 1, 0]
    syms = bits_to_symbols(bits, 1)
    assert syms == [0, 1, 1, 0]
    assert symbols_to_bits(syms, 1) == bits


def test_symbols_qpsk() -> None:
    bits = [0, 0, 0, 1, 1, 1, 1, 0]
    syms = bits_to_symbols(bits, 2)
    assert syms == [0b00, 0b01, 0b11, 0b10]
    assert symbols_to_bits(syms, 2) == bits


def test_incomplete_symbol() -> None:
    with pytest.raises(BabelRadioError) as ei:
        bits_to_symbols([0, 1, 1], 2)
    assert ei.value.code == ErrorCode.INCOMPLETE_SYMBOL
