#!/usr/bin/env python3
"""Example: deterministic transmit/receive simulation without physical RF."""

from __future__ import annotations

from babelradio.core.backend import SimulatedBackend
from babelradio.link import Framer
from babelradio.trace import TraceRecorder, TraceReplayer


def main() -> None:
    backend = SimulatedBackend(start_timestamp_ns=0, start_sequence=0)
    backend.configure(tick_ns=1_000)  # 1 µs ticks
    backend.arm(authorize_transmit=True)
    backend.start()

    framer = Framer()
    recorder = TraceRecorder()

    messages = [b"BabelRadio v0.1", b"hello field", b"deterministic"]

    print("=== Transmit ===")
    for msg in messages:
        frame = backend.make_frame(msg, metadata={"role": "demo"})
        backend.transmit(frame)
        print(f"  TX seq={frame.sequence} ts={frame.timestamp_ns} payload={msg!r}")

    print("\n=== Receive & validate ===")
    received = []
    for frame in backend.receive_all():
        framer.validate(frame)
        recorder.record(frame)
        received.append(frame)
        print(f"  RX seq={frame.sequence} ts={frame.timestamp_ns} payload={frame.payload!r}")

    print("\n=== Record / Replay ===")
    text = recorder.dumps()
    print(f"  recorded {len(recorder)} frames ({len(text)} bytes JSONL)")

    replayer = TraceReplayer.from_string(text)
    replayer.verify_identical(received)
    print("  replay verification: OK (identical content hashes)")

    backend.stop()
    print("\nDone. No physical radio was used.")


if __name__ == "__main__":
    main()
