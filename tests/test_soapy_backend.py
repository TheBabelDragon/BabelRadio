"""Unit tests for SoapySDR backend using the fake driver (no hardware)."""

from __future__ import annotations

import pytest

from babelradio.core.errors import BabelRadioError, ErrorCode
from babelradio.core.lifecycle import BackendState
from babelradio.core.types import Capability
from babelradio.phy.samples import SampleBlock
from tests.fake_soapysdr import Device, install_fake_soapysdr, uninstall_fake_soapysdr


@pytest.fixture(autouse=True)
def _fake_soapy():
    install_fake_soapysdr()
    yield
    uninstall_fake_soapysdr()


def _backend(**kwargs):
    from babelradio.backends.soapysdr import SoapySDRBackend, SoapySDRConfig

    return SoapySDRBackend(SoapySDRConfig(**kwargs) if kwargs else None)


def test_core_import_without_soapy() -> None:
    uninstall_fake_soapysdr()
    import importlib
    import sys

    sys.modules.pop("SoapySDR", None)
    import babelradio

    importlib.reload(babelradio)
    assert babelradio.__version__
    from babelradio.backends import soapysdr as mod

    with pytest.raises(BabelRadioError) as ei:
        mod._import_soapysdr()
    assert ei.value.code == ErrorCode.HARDWARE_UNAVAILABLE
    install_fake_soapysdr()


def test_cf32_roundtrip() -> None:
    from babelradio.backends.soapysdr import cf32_bytes_to_complex, complex_to_cf32_bytes

    samples = (1 + 2j, -0.5 + 0.25j, 0j)
    raw = complex_to_cf32_bytes(samples)
    assert len(raw) == 24
    back = cf32_bytes_to_complex(raw)
    assert len(back) == 3
    assert abs(back[0] - samples[0]) < 1e-6


def test_device_discovery() -> None:
    from babelradio.backends.soapysdr import list_soapy_devices

    devs = list_soapy_devices()
    assert len(devs) >= 1
    assert devs[0]["driver"] == "fake"


def test_configure_lifecycle_and_capabilities() -> None:
    be = _backend(sample_rate_hz=2e6, center_freq_hz=433e6)
    be.configure()
    assert be.state == BackendState.CONFIGURED
    info = be.info()
    assert Capability.HARDWARE in info.capabilities
    assert Capability.STREAM_RECEIVE in info.capabilities
    assert Capability.STREAM_TRANSMIT in info.capabilities
    assert Capability.SIMULATED not in info.capabilities
    be.arm()
    be.start()
    assert be.state == BackendState.RUNNING
    be.stop()
    be.reset()
    assert be.state == BackendState.UNINITIALIZED


def test_rx_only_device_capabilities() -> None:
    Device.num_rx = 1
    Device.num_tx = 0
    be = _backend()
    be.configure()
    assert Capability.STREAM_RECEIVE in be.info().capabilities
    assert Capability.STREAM_TRANSMIT not in be.info().capabilities


def test_receive_samples() -> None:
    be = _backend(sample_rate_hz=1e6)
    be.configure()
    be.arm()
    be.start()
    block = be.receive_samples(4)
    assert block is not None
    assert block.num_samples == 4
    assert block.sample_rate_hz == 1e6
    assert block.metadata["backend"] == "soapysdr"
    assert block.metadata["driver"] == "fake"
    assert abs(block.samples[0] - (0 + 0.5j)) < 1e-6
    assert abs(block.samples[3] - (3 + 0.5j)) < 1e-6
    be.stop()


def test_receive_timeout_returns_none() -> None:
    Device.read_behavior = "timeout"
    be = _backend()
    be.configure()
    be.arm()
    be.start()
    assert be.receive_samples(8, timeout_s=0.01) is None
    be.stop()


def test_receive_overflow_raises() -> None:
    Device.read_behavior = "overflow"
    be = _backend()
    be.configure()
    be.arm()
    be.start()
    with pytest.raises(BabelRadioError) as ei:
        be.receive_samples(8)
    assert ei.value.code == ErrorCode.STREAM_OVERFLOW
    be.stop()


def test_unauthorized_tx_never_calls_driver() -> None:
    be = _backend()
    be.configure()
    be.arm(authorize_transmit=False)
    be.start()
    block = SampleBlock.from_sequence([1 + 0j, 0 + 1j], 1e6)
    with pytest.raises(BabelRadioError) as ei:
        be.transmit_samples(block)
    assert ei.value.code == ErrorCode.TRANSMIT_NOT_AUTHORIZED
    assert Device.written == []
    be.stop()


def test_authorized_tx_writes_cf32() -> None:
    be = _backend()
    be.configure()
    be.arm(authorize_transmit=True)
    be.start()
    block = SampleBlock.from_sequence([1 + 2j, -1 + 0.5j], 1e6, channel_id="0")
    be.transmit_samples(block)
    assert len(Device.written) == 1
    assert len(Device.written[0]) == 16
    be.stop()


def test_tx_underflow_raises() -> None:
    Device.write_behavior = "underflow"
    be = _backend()
    be.configure()
    be.arm(authorize_transmit=True)
    be.start()
    with pytest.raises(BabelRadioError) as ei:
        be.transmit_samples(SampleBlock.from_sequence([1j], 1e6, channel_id="0"))
    assert ei.value.code == ErrorCode.STREAM_UNDERFLOW
    be.stop()


def test_open_failure_no_silent_sim_fallback() -> None:
    Device.fail_open = True
    be = _backend()
    with pytest.raises(BabelRadioError) as ei:
        be.configure()
    assert ei.value.code == ErrorCode.HARDWARE_ERROR
    assert be.state == BackendState.UNINITIALIZED


def test_stream_capability_enforced() -> None:
    Device.num_rx = 0
    Device.num_tx = 0
    be = _backend()
    be.configure()
    be.arm()
    be.start()
    with pytest.raises(BabelRadioError) as ei:
        be.receive_samples(4)
    assert ei.value.code == ErrorCode.CAPABILITY_MISSING
    be.stop()


def test_cleanup_on_stop_and_reset() -> None:
    be = _backend()
    be.configure()
    be.arm()
    be.start()
    be.stop()
    be.reset()
    assert be.state == BackendState.UNINITIALIZED
    be.configure()
    assert be.state == BackendState.CONFIGURED


def test_frame_path_not_implemented() -> None:
    be = _backend()
    be.configure()
    be.arm(authorize_transmit=True)
    be.start()
    from babelradio.core.frame import Frame, FrameHeader
    from babelradio.core.types import TimestampNs

    frame = Frame(
        header=FrameHeader(sequence=0, timestamp_ns=TimestampNs(0), length=1),
        payload=b"x",
    )
    with pytest.raises(BabelRadioError) as ei:
        be.transmit(frame)
    assert ei.value.code == ErrorCode.NOT_IMPLEMENTED
    be.stop()


def test_rx_channel_out_of_range() -> None:
    Device.num_rx = 1
    Device.num_tx = 0
    be = _backend(rx_channel=5)
    with pytest.raises(BabelRadioError) as ei:
        be.configure()
    assert ei.value.code == ErrorCode.CONFIG_INVALID


def test_tx_only_device() -> None:
    Device.num_rx = 0
    Device.num_tx = 1
    be = _backend()
    be.configure()
    assert Capability.STREAM_TRANSMIT in be.info().capabilities
    assert Capability.STREAM_RECEIVE not in be.info().capabilities
    be.arm(authorize_transmit=True)
    be.start()
    be.transmit_samples(SampleBlock.from_sequence([1j], 1e6, channel_id="0"))
    assert len(Device.written) == 1
    be.stop()


def test_hardware_timestamp_when_flag_set() -> None:
    """HAS_TIME flag preserves SoapySDR timeNs unchanged."""
    Device.provide_hw_time = True
    Device.hw_time_ns = 42_000_000_000
    be = _backend()
    be.configure()
    be.arm()
    be.start()
    b1 = be.receive_samples(2)
    b2 = be.receive_samples(2)
    assert b1 is not None and b2 is not None
    assert int(b1.timestamp_ns) == 42_000_000_000
    assert int(b2.timestamp_ns) == 42_000_000_000
    assert b1.metadata["timestamp_source"] == "hardware"
    assert b1.metadata["timestamp_valid"] is True
    assert b2.metadata["timestamp_source"] == "hardware"
    assert b2.metadata["timestamp_valid"] is True
    be.stop()


def test_monotonic_fallback_timestamp() -> None:
    """Fallback uses host monotonic time, not accumulated sample duration."""
    import time

    Device.provide_hw_time = False
    be = _backend()
    be.configure()
    be.arm()
    be.start()
    t0 = time.monotonic_ns()
    b1 = be.receive_samples(4)
    b2 = be.receive_samples(4)
    t1 = time.monotonic_ns()
    assert b1 is not None and b2 is not None
    assert b1.metadata["timestamp_source"] == "monotonic_fallback"
    assert b1.metadata["timestamp_valid"] is False
    assert b2.metadata["timestamp_source"] == "monotonic_fallback"
    assert b2.metadata["timestamp_valid"] is False
    assert int(b2.timestamp_ns) >= int(b1.timestamp_ns)
    assert t0 <= int(b1.timestamp_ns) <= t1
    assert t0 <= int(b2.timestamp_ns) <= t1
    assert int(b1.timestamp_ns) > 1_000_000
    be.stop()


def test_tx_rejects_rate_mismatch() -> None:
    be = _backend(sample_rate_hz=1e6)
    be.configure()
    be.arm(authorize_transmit=True)
    be.start()
    bad = SampleBlock.from_sequence([1j], 2e6, channel_id="0")
    with pytest.raises(BabelRadioError) as ei:
        be.transmit_samples(bad)
    assert ei.value.code == ErrorCode.CONFIG_INVALID
    assert Device.written == []
    be.stop()


def test_tx_rejects_channel_mismatch() -> None:
    be = _backend(tx_channel=0)
    be.configure()
    be.arm(authorize_transmit=True)
    be.start()
    bad = SampleBlock.from_sequence([1j], 1e6, channel_id="1")
    with pytest.raises(BabelRadioError) as ei:
        be.transmit_samples(bad)
    assert ei.value.code == ErrorCode.CONFIG_INVALID
    assert Device.written == []
    be.stop()


def test_tx_rejects_nan_sample() -> None:
    be = _backend()
    be.configure()
    be.arm(authorize_transmit=True)
    be.start()
    with pytest.raises(BabelRadioError) as ei:
        SampleBlock.from_sequence([complex(float("nan"), 0.0)], 1e6)
    assert ei.value.code == ErrorCode.INVALID_SAMPLE
    be.stop()


def test_short_write_raises() -> None:
    Device.write_behavior = "short"
    be = _backend()
    be.configure()
    be.arm(authorize_transmit=True)
    be.start()
    with pytest.raises(BabelRadioError) as ei:
        be.transmit_samples(SampleBlock.from_sequence([1j, 2j], 1e6, channel_id="0"))
    assert ei.value.code == ErrorCode.STREAM_ERROR
    be.stop()


def test_driver_exception_on_read() -> None:
    Device.read_behavior = "error"
    be = _backend()
    be.configure()
    be.arm()
    be.start()
    with pytest.raises(BabelRadioError) as ei:
        be.receive_samples(4)
    assert ei.value.code == ErrorCode.STREAM_ERROR
    be.stop()


def test_partial_setup_tx_failure_cleans_up() -> None:
    Device.num_rx = 1
    Device.num_tx = 1
    Device.setup_tx_fail = True
    be = _backend()
    with pytest.raises(BabelRadioError) as ei:
        be.configure()
    assert ei.value.code == ErrorCode.STREAM_ERROR
    assert be.state == BackendState.UNINITIALIZED
    assert Capability.STREAM_RECEIVE not in be.info().capabilities
    assert Capability.STREAM_TRANSMIT not in be.info().capabilities


def test_activate_failure_cleans_up() -> None:
    Device.activate_fail = True
    be = _backend()
    be.configure()
    be.arm()
    with pytest.raises(BabelRadioError) as ei:
        be.start()
    assert ei.value.code == ErrorCode.STREAM_ERROR
    assert be._device is None
    assert Capability.STREAM_RECEIVE not in be.info().capabilities


def test_reset_clears_capabilities() -> None:
    be = _backend()
    be.configure()
    assert Capability.STREAM_RECEIVE in be.info().capabilities
    be.reset()
    assert be.state == BackendState.UNINITIALIZED
    assert be.info().capabilities == frozenset({Capability.HARDWARE})
