"""Tests for SampleBlock validation, immutability, and serialization."""

from __future__ import annotations

from types import MappingProxyType

import pytest

from babelradio.core.errors import BabelRadioError, ErrorCode
from babelradio.phy.samples import SampleBlock, SampleBuffer, SampleFormat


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


def test_numeric_conversion_then_validate() -> None:
    """Ints/floats are normalized to complex and still fully validated."""
    b = SampleBlock.from_sequence([1, -1.0, 0.5 + 0.5j], sample_rate_hz=1e3)
    assert b.samples == (1 + 0j, -1 + 0j, 0.5 + 0.5j)
    assert isinstance(b.samples, tuple)


def test_nan_in_later_sample_after_numeric() -> None:
    """NaN after a convertible int must still be rejected (no early break)."""
    with pytest.raises(BabelRadioError) as ei:
        SampleBlock(samples=(1, complex(float("nan"), 0.0)), sample_rate_hz=1e3)  # type: ignore[arg-type]
    assert ei.value.code == ErrorCode.INVALID_SAMPLE


def test_inf_in_later_sample() -> None:
    with pytest.raises(BabelRadioError) as ei:
        SampleBlock.from_sequence([0 + 0j, complex(0.0, float("inf"))], sample_rate_hz=1e3)
    assert ei.value.code == ErrorCode.INVALID_SAMPLE


def test_unsupported_sample_type() -> None:
    with pytest.raises(BabelRadioError) as ei:
        SampleBlock.from_sequence(["not-a-sample"], sample_rate_hz=1e3)  # type: ignore[list-item]
    assert ei.value.code == ErrorCode.INVALID_SAMPLE


def test_mutable_list_not_retained() -> None:
    """Direct construction with a list must store an immutable tuple copy."""
    owned: list[complex] = [1 + 0j, 2 + 0j]
    block = SampleBlock(samples=owned, sample_rate_hz=1e3)  # type: ignore[arg-type]
    assert isinstance(block.samples, tuple)
    owned[0] = 99 + 0j
    assert block.samples[0] == 1 + 0j


def test_metadata_input_isolation() -> None:
    """Mutating the original input dict must not affect stored metadata."""
    meta: dict = {"outer": {"inner": 1}, "list": [1, 2]}
    block = SampleBlock.from_sequence([1 + 0j], sample_rate_hz=1e3, metadata=meta)
    meta["outer"]["inner"] = 99
    meta["list"].append(3)
    meta["new"] = "x"
    assert block.metadata["outer"]["inner"] == 1
    assert list(block.metadata["list"]) == [1, 2]
    assert "new" not in block.metadata


def test_metadata_returned_ref_immutable() -> None:
    """Mutation through the returned metadata reference must be rejected."""
    block = SampleBlock.from_sequence(
        [1 + 0j], sample_rate_hz=1e3, metadata={"outer": {"inner": 1}, "list": [1, 2]}
    )
    assert isinstance(block.metadata, MappingProxyType)
    with pytest.raises(TypeError):
        block.metadata["x"] = 1  # type: ignore[index]
    with pytest.raises(TypeError):
        block.metadata["outer"]["inner"] = 42  # type: ignore[index]
    with pytest.raises((TypeError, AttributeError)):
        block.metadata["list"].append(3)  # type: ignore[attr-defined]


def test_sample_buffer_metadata_immutable() -> None:
    meta: dict = {"nested": {"k": "v"}, "items": [1]}
    buf = SampleBuffer(
        data=b"",
        format=SampleFormat.BYTES,
        sample_rate_hz=1e3,
        num_samples=0,
        metadata=meta,
    )
    meta["nested"]["k"] = "mutated"
    meta["items"].append(2)
    assert buf.metadata["nested"]["k"] == "v"
    assert list(buf.metadata["items"]) == [1]
    with pytest.raises(TypeError):
        buf.metadata["nested"]["k"] = "nope"  # type: ignore[index]
    with pytest.raises(TypeError):
        buf.metadata["x"] = 1  # type: ignore[index]
