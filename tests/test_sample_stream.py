"""Sample streaming API on RadioBackend / SimulatedBackend."""

from __future__ import annotations

import pytest

from babelradio.core.backend import SimulatedBackend
from babelradio.core.errors import BabelRadioError, ErrorCode
from babelradio.core.types import Capability
from babelradio.phy.samples import SampleBlock


def test_simulated_advertises_stream_caps() -> None:
    be = SimulatedBackend()
    caps = be.info().capabilities
    assert Capability.STREAM_RECEIVE in caps
    assert Capability.STREAM_TRANSMIT in caps


def test_simulated_sample_loopback() -> None:
    be = SimulatedBackend()
    be.configure(sample_rate_hz=2e6)
    be.arm(authorize_transmit=True)
    be.start()
    block = SampleBlock.from_sequence([1 + 0j, 0 + 1j, -1 + 0j], 2e6, channel_id="0")
    be.transmit_samples(block)
    got = be.receive_samples(10)
    assert got is not None
    assert got.samples == block.samples
    assert got.sample_rate_hz == 2e6
    assert be.receive_samples(1) is None
    be.stop()


def test_simulated_unauthorized_sample_tx() -> None:
    be = SimulatedBackend()
    be.configure()
    be.arm(authorize_transmit=False)
    be.start()
    with pytest.raises(BabelRadioError) as ei:
        be.transmit_samples(SampleBlock.from_sequence([1j], 1e6))
    assert ei.value.code == ErrorCode.TRANSMIT_NOT_AUTHORIZED
    be.stop()


def test_inject_samples() -> None:
    be = SimulatedBackend()
    be.configure()
    be.arm()
    be.start()
    block = SampleBlock.from_sequence([3 + 4j], 1e6)
    be.inject_samples(block)
    got = be.receive_samples(1)
    assert got is not None
    assert got.samples == (3 + 4j,)
    be.stop()


def test_receive_samples_partial_split() -> None:
    be = SimulatedBackend()
    be.configure()
    be.arm()
    be.start()
    be.inject_samples(SampleBlock.from_sequence([1j, 2j, 3j, 4j], 1e6))
    a = be.receive_samples(2)
    b = be.receive_samples(10)
    assert a is not None and b is not None
    assert a.samples == (1j, 2j)
    assert b.samples == (3j, 4j)
    be.stop()


def test_num_samples_validation() -> None:
    be = SimulatedBackend()
    be.configure()
    be.arm()
    be.start()
    with pytest.raises(BabelRadioError) as ei:
        be.receive_samples(0)
    assert ei.value.code == ErrorCode.CONFIG_INVALID
    with pytest.raises(BabelRadioError) as ei:
        be.receive_samples(-1)
    assert ei.value.code == ErrorCode.CONFIG_INVALID
    be.stop()
