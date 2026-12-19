"""Numeric validation: NaN, infinity, invalid rates/gain/sps."""

from __future__ import annotations

import pytest

from babelradio.core.errors import BabelRadioError, ErrorCode
from babelradio.phy.channel import ChannelConfig
from babelradio.phy.samples import SampleBlock
from babelradio.pipeline import BasebandPipeline


def test_nan_sample_rate() -> None:
    with pytest.raises(BabelRadioError) as ei:
        SampleBlock.from_sequence([1 + 0j], sample_rate_hz=float("nan"))
    assert ei.value.code == ErrorCode.INVALID_SAMPLE_RATE


def test_inf_sample_rate() -> None:
    with pytest.raises(BabelRadioError) as ei:
        SampleBlock.from_sequence([1 + 0j], sample_rate_hz=float("inf"))
    assert ei.value.code == ErrorCode.INVALID_SAMPLE_RATE


def test_nan_iq_component() -> None:
    with pytest.raises(BabelRadioError) as ei:
        SampleBlock.from_sequence([complex(float("nan"), 0.0)], sample_rate_hz=1e3)
    assert ei.value.code == ErrorCode.INVALID_SAMPLE


def test_inf_iq_component() -> None:
    with pytest.raises(BabelRadioError) as ei:
        SampleBlock.from_sequence([complex(0.0, float("inf"))], sample_rate_hz=1e3)
    assert ei.value.code == ErrorCode.INVALID_SAMPLE


def test_nan_gain() -> None:
    with pytest.raises(BabelRadioError) as ei:
        ChannelConfig(gain=float("nan"))
    assert ei.value.code == ErrorCode.CHANNEL_CONFIG


def test_inf_noise() -> None:
    with pytest.raises(BabelRadioError) as ei:
        ChannelConfig(noise_std=float("inf"))
    assert ei.value.code == ErrorCode.CHANNEL_CONFIG


def test_invalid_sps() -> None:
    with pytest.raises(BabelRadioError) as ei:
        BasebandPipeline(samples_per_symbol=0)
    assert ei.value.code == ErrorCode.CONFIG_INVALID


def test_pipeline_rejects_nan_rate() -> None:
    with pytest.raises(BabelRadioError) as ei:
        BasebandPipeline(sample_rate_hz=float("nan"))
    assert ei.value.code == ErrorCode.INVALID_SAMPLE_RATE


def test_metadata_not_shared() -> None:
    meta = {"k": "v"}
    block = SampleBlock.from_sequence([1 + 0j], sample_rate_hz=1e3, metadata=meta)
    meta["k"] = "mutated"
    assert block.metadata["k"] == "v"
    with pytest.raises(TypeError):
        block.metadata["k"] = "nope"  # type: ignore[index]


def test_sampleblock_constructor_metadata_not_shared() -> None:
    meta = {"k": "v"}
    block = SampleBlock(samples=(1 + 0j,), sample_rate_hz=1e3, metadata=meta)
    meta["k"] = "mutated"
    assert block.metadata["k"] == "v"
    with pytest.raises(TypeError):
        block.metadata["k"] = "nope"  # type: ignore[index]


def test_frame_metadata_not_shared() -> None:
    from babelradio.core.frame import Frame, FrameHeader
    from babelradio.core.types import TimestampNs

    meta = {"k": "v", "nested": {"a": 1}}
    frame = Frame(
        header=FrameHeader(sequence=0, timestamp_ns=TimestampNs(0), length=0),
        payload=b"",
        metadata=meta,
    )
    meta["k"] = "mutated"
    meta["nested"]["a"] = 99
    assert frame.metadata["k"] == "v"
    assert frame.metadata["nested"]["a"] == 1
    with pytest.raises(TypeError):
        frame.metadata["k"] = "nope"  # type: ignore[index]
    with pytest.raises(TypeError):
        frame.metadata["nested"]["a"] = 2  # type: ignore[index]


def test_samplebuffer_nan_rate() -> None:
    from babelradio.phy.samples import SampleBuffer, SampleFormat

    with pytest.raises(BabelRadioError) as ei:
        SampleBuffer(
            data=b"",
            format=SampleFormat.BYTES,
            sample_rate_hz=float("nan"),
            num_samples=0,
        )
    assert ei.value.code == ErrorCode.INVALID_SAMPLE_RATE


def test_samplebuffer_inf_rate() -> None:
    from babelradio.phy.samples import SampleBuffer, SampleFormat

    with pytest.raises(BabelRadioError) as ei:
        SampleBuffer(
            data=b"",
            format=SampleFormat.BYTES,
            sample_rate_hz=float("inf"),
            num_samples=0,
        )
    assert ei.value.code == ErrorCode.INVALID_SAMPLE_RATE


def test_scale_rejects_nan_gain() -> None:
    block = SampleBlock.from_sequence([1 + 0j], sample_rate_hz=1e3)
    with pytest.raises(BabelRadioError) as ei:
        block.scale(float("nan"))
    assert ei.value.code == ErrorCode.INVALID_SAMPLE
