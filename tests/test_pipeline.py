"""End-to-end baseband pipeline tests."""

import pytest

from babelradio.core.errors import BabelRadioError, ErrorCode
from babelradio.phy.channel import ChannelConfig
from babelradio.pipeline import BasebandPipeline


@pytest.mark.parametrize("modulation", ["bpsk", "qpsk"])
def test_noise_free_recovery(modulation: str) -> None:
    pipe = BasebandPipeline(modulation=modulation, sample_rate_hz=1e6)
    for payload in [b"", b"a", b"hello field", bytes(range(32))]:
        result = pipe.run(payload)
        assert result.verified
        assert result.recovered_frame.payload == payload
        assert result.recovered_frame.sequence == result.original_frame.sequence
        assert result.recovered_frame.timestamp_ns == result.original_frame.timestamp_ns


def test_sequence_monotonic() -> None:
    pipe = BasebandPipeline(modulation="qpsk")
    r0 = pipe.run(b"one")
    r1 = pipe.run(b"two")
    assert r1.original_frame.sequence == r0.original_frame.sequence + 1
    assert r1.original_frame.timestamp_ns > r0.original_frame.timestamp_ns


def test_repeated_runs_identical() -> None:
    cfg = ChannelConfig(gain=1.0, noise_std=0.0, seed=7)
    payloads = [b"alpha", b"beta"]
    results_a = []
    results_b = []
    for _ in range(2):
        pipe = BasebandPipeline(modulation="qpsk", channel=cfg)
        batch = [pipe.run(p) for p in payloads]
        if not results_a:
            results_a = batch
        else:
            results_b = batch
    for a, b in zip(results_a, results_b, strict=True):
        assert a.tx_samples.samples == b.tx_samples.samples
        assert a.rx_samples.samples == b.rx_samples.samples
        assert a.wire_bytes == b.wire_bytes
        assert a.recovered_frame.content_hash() == b.recovered_frame.content_hash()


def test_high_noise_fails_integrity() -> None:
    """High AWGN corrupts wire bits; CRC or framing check must reject."""
    cfg = ChannelConfig(gain=1.0, noise_std=10.0, seed=1)
    pipe = BasebandPipeline(modulation="bpsk", channel=cfg)
    with pytest.raises(BabelRadioError) as ei:
        pipe.run(b"sensitive-payload-data!!", require_match=True)
    assert ei.value.code in {
        ErrorCode.PIPELINE_CORRUPT,
        ErrorCode.CRC_MISMATCH,
        ErrorCode.FRAME_TRUNCATED,
        ErrorCode.UNSUPPORTED_VERSION,
        ErrorCode.INVALID_FRAME,
        ErrorCode.DEMOD_FAILED,
        ErrorCode.BIT_ALIGNMENT,
    }


def test_unsupported_modulation() -> None:
    with pytest.raises(BabelRadioError) as ei:
        BasebandPipeline(modulation="16qam")
    assert ei.value.code == ErrorCode.CONFIG_INVALID
