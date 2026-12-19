"""Tests for BPSK/QPSK modulation and demodulation."""

import math

import pytest

from babelradio.core.errors import BabelRadioError, ErrorCode
from babelradio.phy.modulation import (
    BPSKDemodulator,
    BPSKModulator,
    QPSKDemodulator,
    QPSKModulator,
)
from babelradio.phy.samples import SampleBlock


@pytest.mark.parametrize(
    "mod_cls,dem_cls",
    [
        (BPSKModulator, BPSKDemodulator),
        (QPSKModulator, QPSKDemodulator),
    ],
)
def test_roundtrip_bytes(mod_cls: type, dem_cls: type) -> None:
    mod = mod_cls()
    dem = dem_cls()
    for payload in [b"", b"\x00", b"\xff", b"hello", b"BabelRadio v0.2", bytes(range(64))]:
        block = mod.modulate_bytes(payload, sample_rate_hz=1e6)
        recovered = dem.demodulate_bytes(block, expected_bytes=len(payload))
        assert recovered == payload


def test_bpsk_known_constellation() -> None:
    mod = BPSKModulator()
    block = mod.modulate_bits([0, 1], sample_rate_hz=1e3)
    assert block.samples[0] == complex(1.0, 0.0)
    assert block.samples[1] == complex(-1.0, 0.0)


def test_qpsk_gray_constellation() -> None:
    mod = QPSKModulator()
    block = mod.modulate_bits([0, 0, 0, 1, 1, 1, 1, 0], sample_rate_hz=1e3)
    inv = 1.0 / math.sqrt(2.0)
    expected = [
        complex(inv, inv),
        complex(-inv, inv),
        complex(-inv, -inv),
        complex(inv, -inv),
    ]
    for got, exp in zip(block.samples, expected, strict=True):
        assert abs(got - exp) < 1e-12


def test_samples_per_symbol() -> None:
    mod = QPSKModulator()
    dem = QPSKDemodulator()
    payload = b"sps"
    block = mod.modulate_bytes(payload, sample_rate_hz=1e6, samples_per_symbol=4)
    assert block.num_samples == len(payload) * 8 // 2 * 4
    recovered = dem.demodulate_bytes(block, samples_per_symbol=4, expected_bytes=len(payload))
    assert recovered == payload


def test_incomplete_samples() -> None:
    dem = BPSKDemodulator()
    block = SampleBlock.from_sequence([1 + 0j, -1 + 0j, 1 + 0j], sample_rate_hz=1e3)
    with pytest.raises(BabelRadioError) as ei:
        dem.demodulate_bits(block, samples_per_symbol=2)
    assert ei.value.code == ErrorCode.INCOMPLETE_SYMBOL


def test_invalid_sample_rate() -> None:
    mod = BPSKModulator()
    with pytest.raises(BabelRadioError) as ei:
        mod.modulate_bytes(b"x", sample_rate_hz=0)
    assert ei.value.code == ErrorCode.INVALID_SAMPLE_RATE


def test_empty_block() -> None:
    dem = QPSKDemodulator()
    block = SampleBlock.from_sequence([], sample_rate_hz=1e3)
    assert dem.demodulate_bits(block) == []
