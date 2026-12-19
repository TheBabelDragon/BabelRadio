"""Tests for SampleBlock validation and serialization."""

import pytest

from babelradio.core.errors import BabelRadioError, ErrorCode
from babelradio.phy.samples import SampleBlock


def test_valid_block() -> None:
    b = SampleBlock.from_sequence([1 + 0j, -1 + 1j], sample_rate_hz=48000.0)
    assert b.num_samples == 2
    assert b.sample_rate_hz == 48000.0


def test_invalid_rate() -> None:
    with pytest.raises(BabelRadioError) as ei:
        SampleBlock.from_sequence([1 + 0j], sample_rate_hz=-1)
    assert ei.value.code == ErrorCode.INVALID_SAMPLE_RATE


def test_serialization_roundtrip() -> None:
    original = SampleBlock.from_sequence(
        [0.5 + 0.25j, -0.5 + 0.0j, 0.0 - 1.0j],
        sample_rate_hz=1e6,
        channel_id="rx0",
    )
    raw = original.to_interleaved_f64()
    restored = SampleBlock.from_interleaved_f64(raw, sample_rate_hz=1e6, channel_id="rx0")
    assert restored.num_samples == original.num_samples
    for a, b in zip(original.samples, restored.samples, strict=True):
        assert abs(a - b) < 1e-15


def test_bad_serialization_length() -> None:
    with pytest.raises(BabelRadioError) as ei:
        SampleBlock.from_interleaved_f64(b"\x00" * 15, sample_rate_hz=1e3)
    assert ei.value.code == ErrorCode.INVALID_SAMPLE


def test_scale() -> None:
    b = SampleBlock.from_sequence([1 + 1j], sample_rate_hz=1e3)
    s = b.scale(3.0)
    assert s.samples[0] == complex(3, 3)
