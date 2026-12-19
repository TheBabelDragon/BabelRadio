#!/usr/bin/env python3
"""Receive-only SoapySDR example (default). Transmit requires --tx opt-in.

Requires SoapySDR installed separately. This example does not claim any
particular hardware was tested — it opens whatever device SoapySDR enumerates.

Usage:
  python examples/soapy_sdr_receive.py
  python examples/soapy_sdr_receive.py --args "driver=rtlsdr" --freq 100e6
  python examples/soapy_sdr_receive.py --tx   # explicit TX opt-in (still needs hardware)
"""

from __future__ import annotations

import argparse
import sys


def main() -> int:
    parser = argparse.ArgumentParser(description="BabelRadio SoapySDR receive example")
    parser.add_argument("--args", default="", help="SoapySDR device arguments")
    parser.add_argument("--freq", type=float, default=100e6, help="Center frequency Hz")
    parser.add_argument("--rate", type=float, default=1e6, help="Sample rate Hz")
    parser.add_argument("--gain", type=float, default=None, help="RX gain dB")
    parser.add_argument("--num-samples", type=int, default=1024, help="Samples per read")
    parser.add_argument("--reads", type=int, default=3, help="Number of RX reads")
    parser.add_argument(
        "--tx",
        action="store_true",
        help="Opt-in: also demonstrate a short TX (requires TX-capable device)",
    )
    args = parser.parse_args()

    try:
        from babelradio.backends.soapysdr import (
            SoapySDRBackend,
            SoapySDRConfig,
            list_soapy_devices,
        )
    except Exception as exc:
        print(f"Failed to import SoapySDR backend: {exc}", file=sys.stderr)
        return 1

    try:
        devices = list_soapy_devices()
    except Exception as exc:
        print(f"SoapySDR not available or enumerate failed: {exc}", file=sys.stderr)
        print("Install SoapySDR separately; BabelRadio core does not bundle it.")
        return 1

    print(f"Enumerated {len(devices)} SoapySDR device(s):")
    for d in devices:
        print(f"  {d}")

    cfg = SoapySDRConfig(
        args=args.args,
        sample_rate_hz=args.rate,
        center_freq_hz=args.freq,
        rx_gain_db=args.gain,
    )
    backend = SoapySDRBackend(cfg)
    try:
        backend.configure()
    except Exception as exc:
        print(f"configure failed: {exc}", file=sys.stderr)
        return 1

    print(f"Backend: {backend.info().description}")
    print(f"Capabilities: {sorted(c.value for c in backend.info().capabilities)}")

    backend.arm(authorize_transmit=args.tx)
    backend.start()
    try:
        for i in range(args.reads):
            block = backend.receive_samples(args.num_samples, timeout_s=2.0)
            if block is None:
                print(f"  read {i}: timeout / no data")
                continue
            print(
                f"  read {i}: n={block.num_samples} rate={block.sample_rate_hz} "
                f"ch={block.channel_id} ts={int(block.timestamp_ns)}"
            )

        if args.tx:
            from babelradio.phy.samples import SampleBlock

            print("TX opt-in: sending a short zero block")
            zeros = SampleBlock.from_sequence([0j] * 256, args.rate)
            backend.transmit_samples(zeros)
            print("  TX complete")
    finally:
        backend.stop()
        backend.reset()

    print("OK - SoapySDR receive example finished.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
