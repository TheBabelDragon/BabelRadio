"""Tests for deterministic software channel."""

import pytest

from babelradio.core.errors import BabelRadioError, ErrorCode
from babelradio.phy.channel import ChannelConfig, SoftwareChannel
from babelradio.phy.modulation import QPSKModulator
from babelradio.phy.samples import SampleBlock


def test_clean_loopback() -> None:
    mod = QPSKModulator()
    block = mod.modulate_bytes(b"loop", sample_rate_hz=1e6)
    ch = SoftwareChannel(ChannelConfig(gain=1.0, noise_std=0.0, seed=0))
    out = ch.apply(block)
    assert out.samples == block.samples
    assert out.sample_rate_hz == block.sample_rate_hz
    assert out.timestamp_ns == block.timestamp_ns


def test_gain() -> None:
    block = SampleBlock.from_sequence([1 + 1j, -1 + 0j], sample_rate_hz=1e3)
    out = SoftwareChannel(ChannelConfig(gain=2.0)).apply(block)
    assert out.samples[0] == complex(2, 2)
    assert out.samples[1] == complex(-2, 0)


def test_deterministic_noise() -> None:
    block = SampleBlock.from_sequence([1 + 0j] * 16, sample_rate_hz=1e3)
    cfg = ChannelConfig(gain=1.0, noise_std=0.1, seed=42)
    a = SoftwareChannel(cfg).apply(block)
    b = SoftwareChannel(cfg).apply(block)
    assert a.samples == b.samples
    c = SoftwareChannel(ChannelConfig(gain=1.0, noise_std=0.1, seed=99)).apply(block)
    assert c.samples != a.samples


def test_invalid_gain() -> None:
    with pytest.raises(BabelRadioError) as ei:
        ChannelConfig(gain=-1.0)
    assert ei.value.code == ErrorCode.CHANNEL_CONFIG
