#!/usr/bin/env python3
"""Example: fragment a message, ARQ stop-and-wait, reassemble after PHY loopback.

ACK/NACK are *simulated* in this milestone: the ARQ state machine is advanced
locally with pack_ack(...). Control frames are not yet bidirectionally carried
through the PHY. Timeouts remain caller-driven and deterministic.
"""

from __future__ import annotations

from babelradio.core.frame import Frame, FrameHeader
from babelradio.link import (
    ARQConfig,
    FragmentConfig,
    Fragmenter,
    Reassembler,
    ReassemblyStatus,
    StopAndWaitARQ,
    pack_ack,
)
from babelradio.phy.channel import ChannelConfig
from babelradio.pipeline import BasebandPipeline


def main() -> None:
    message = b"BabelRadio v0.3 - fragmented reliable delivery over baseband"

    frag_cfg = FragmentConfig(max_payload=24)
    frag = Fragmenter(frag_cfg)
    reasm = Reassembler(frag_cfg)
    frames = frag.fragment(message)
    print(f"Fragmented into {len(frames)} frames (max_payload={frag_cfg.max_payload})")

    pipe = BasebandPipeline(
        modulation="qpsk",
        channel=ChannelConfig(gain=1.0, noise_std=0.0, seed=0),
    )
    arq = StopAndWaitARQ(ARQConfig(max_retries=2))

    print("=== TX with stop-and-wait ARQ (simulated local ACK) ===")
    print("    (ACK not transmitted through PHY in v0.3)")
    complete: bytes | None = None
    for frame in frames:
        arq.begin_send(frame)
        result = pipe.run(frame.payload)
        assert result.verified
        # Simulated receiver ACK — local only, not PHY-transported.
        arq.on_ack(pack_ack(frame.sequence))
        print(f"  seq={frame.sequence} wire={len(result.wire_bytes)} ACK ok (simulated)")

        recovered = Frame(
            header=FrameHeader(
                sequence=result.recovered_frame.sequence,
                timestamp_ns=result.recovered_frame.timestamp_ns,
                length=len(result.recovered_frame.payload),
            ),
            payload=result.recovered_frame.payload,
        )
        status = reasm.offer(recovered)
        print(f"    reassembly: {status.status.value}")
        if status.status == ReassemblyStatus.COMPLETE:
            complete = status.message

    assert complete is not None, "reassembly never completed"
    assert complete == message
    assert reasm.incomplete_count == 0
    print(f"\nReassembled ({len(complete)} bytes): {complete!r}")
    print("OK - fragmented reliable link example succeeded.")


if __name__ == "__main__":
    main()
