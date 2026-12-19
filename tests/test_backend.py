"""Tests for RadioBackend and SimulatedBackend."""

import pytest

from babelradio.core.backend import SimulatedBackend
from babelradio.core.errors import BabelRadioError, ErrorCode
from babelradio.core.lifecycle import BackendState
from babelradio.core.types import Capability


def test_capability_discovery() -> None:
    backend = SimulatedBackend()
    info = backend.info()
    assert info.name == "simulated"
    assert Capability.SIMULATED in info.capabilities
    assert Capability.TRANSMIT in info.capabilities
    assert Capability.RECEIVE in info.capabilities
    assert Capability.TIMESTAMP_MONOTONIC in info.capabilities


def test_lifecycle_and_transmit_authorization() -> None:
    backend = SimulatedBackend()
    assert backend.state == BackendState.UNINITIALIZED

    backend.configure(tick_ns=100)
    assert backend.state == BackendState.CONFIGURED

    backend.arm(authorize_transmit=False)
    assert backend.state == BackendState.ARMED
    assert not backend.transmit_authorized

    backend.start()
    assert backend.state == BackendState.RUNNING

    frame = backend.make_frame(b"hello")
    with pytest.raises(BabelRadioError) as ei:
        backend.transmit(frame)
    assert ei.value.code == ErrorCode.TRANSMIT_NOT_AUTHORIZED

    backend.stop()
    backend.arm(authorize_transmit=True)
    backend.start()
    backend.transmit(frame)

    received = list(backend.receive_all())
    assert len(received) == 1
    assert received[0].payload == b"hello"
    assert received[0].content_hash() == frame.content_hash()


def test_inject_and_receive() -> None:
    backend = SimulatedBackend(start_timestamp_ns=0, start_sequence=10)
    backend.configure()
    backend.arm()
    backend.start()

    f1 = backend.inject(b"a")
    f2 = backend.inject(b"bb")
    assert f1.sequence == 10
    assert f2.sequence == 11
    assert f1.timestamp_ns < f2.timestamp_ns

    assert backend.receive().payload == b"a"
    assert backend.receive().payload == b"bb"
    assert backend.receive() is None


def test_no_start_without_arm() -> None:
    backend = SimulatedBackend()
    backend.configure()
    with pytest.raises(BabelRadioError) as ei:
        backend.start()
    assert ei.value.code == ErrorCode.INVALID_STATE
