#!/usr/bin/env python3
"""Example: payload -> QPSK -> deterministic channel -> recovery."""

from __future__ import annotations

from babelradio.phy.channel import ChannelConfig
from babelradio.pipeline import BasebandPipeline


def main() -> None:
    payload = b"BabelRadio baseband v0.2 - deterministic IQ loopback"

    pipe = BasebandPipeline(
        modulation="qpsk",
        sample_rate_hz=1_000_000.0,
        samples_per_symbol=1,
        channel=ChannelConfig(gain=1.0, noise_std=0.0, seed=0),
    )

    print("=== Encode & modulate (QPSK) ===")
    result = pipe.run(payload)
    frame = result.original_frame
    print(f"  sequence     : {frame.sequence}")
    print(f"  timestamp_ns : {frame.timestamp_ns}")
    print(f"  payload      : {payload!r}")
    print(f"  payload_len  : {len(payload)} bytes")
    print(f"  tx_samples   : {result.tx_samples.num_samples}")
    print(f"  modulation   : {result.modulation}")
    print(f"  content_hash : {frame.content_hash()[:16]}...")

    print("\n=== Channel (clean loopback) ===")
    print(f"  gain={pipe.channel_config.gain}  noise_std={pipe.channel_config.noise_std}")
    print(f"  rx_samples   : {result.rx_samples.num_samples}")

    print("\n=== Demodulate & recover ===")
    recovered = result.recovered_frame
    print(f"  recovered    : {recovered.payload!r}")
    print(f"  sequence     : {recovered.sequence} (preserved)")
    print(f"  timestamp_ns : {recovered.timestamp_ns} (preserved)")
    print(f"  verified     : {result.verified}")
    print(f"  hash match   : {recovered.content_hash() == frame.content_hash()}")

    assert result.verified
    assert recovered.payload == payload
    print("\nOK - end-to-end baseband loopback succeeded.")


if __name__ == "__main__":
    main()
