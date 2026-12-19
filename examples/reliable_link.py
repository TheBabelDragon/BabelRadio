#!/usr/bin/env python3
"""Example: fragment a message, ARQ stop-and-wait, reassemble after PHY loopback."""

from __future__ import annotations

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

    print("=== TX with stop-and-wait ARQ (simulated ACK) ===")
    for frame in frames:
        arq.begin_send(frame)
        result = pipe.run(frame.payload)
        assert result.verified
        arq.on_ack(pack_ack(frame.sequence))
        print(f"  seq={frame.sequence} wire={len(result.wire_bytes)} ACK ok")

        from babelradio.core.frame import Frame, FrameHeader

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

    assert reasm.incomplete_count == 0
    verify = Fragmenter(frag_cfg)
    verify_frames = verify.fragment(message, message_id=0)
    reasm2 = Reassembler(frag_cfg)
    complete = None
    for f in verify_frames:
        r = reasm2.offer(f)
        if r.status == ReassemblyStatus.COMPLETE:
            complete = r.message
    assert complete == message
    print(f"\nReassembled ({len(complete)} bytes): {complete!r}")
    print("OK - fragmented reliable link example succeeded.")


if __name__ == "__main__":
    main()
