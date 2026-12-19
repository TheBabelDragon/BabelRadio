"""End-to-end: fragment -> wire/PHY pipeline -> reassemble."""

from __future__ import annotations

from babelradio.link import FragmentConfig, Fragmenter, Reassembler, ReassemblyStatus
from babelradio.phy.channel import ChannelConfig
from babelradio.pipeline import BasebandPipeline
from babelradio.protocol import BinaryMessageAdapter


def test_fragmented_message_through_baseband() -> None:
    cfg = FragmentConfig(max_payload=32)
    frag = Fragmenter(cfg)
    reasm = Reassembler(cfg)
    message = b"BabelRadio v0.3 reliable link " * 4

    frames = frag.fragment(message)
    assert len(frames) > 1

    pipe = BasebandPipeline(
        modulation="qpsk",
        channel=ChannelConfig(gain=1.0, noise_std=0.0, seed=0),
    )

    recovered_frames = []
    for frame in frames:
        result = pipe.run(frame.payload)
        assert result.verified
        from babelradio.core.frame import Frame, FrameHeader

        recovered_frames.append(
            Frame(
                header=FrameHeader(
                    sequence=result.recovered_frame.sequence,
                    timestamp_ns=result.recovered_frame.timestamp_ns,
                    length=len(result.recovered_frame.payload),
                ),
                payload=result.recovered_frame.payload,
            )
        )

    recovered_frames = list(reversed(recovered_frames))
    complete = None
    for f in recovered_frames:
        r = reasm.offer(f)
        if r.status == ReassemblyStatus.COMPLETE:
            complete = r.message
    assert complete == message


def test_binary_adapter_then_fragment_then_phy() -> None:
    ad = BinaryMessageAdapter()
    app = {"type": 7, "body": b"structured-application-payload-xxx"}
    encoded = ad.encode(app, sequence=0, timestamp_ns=1000)
    cfg = FragmentConfig(max_payload=16)
    frag = Fragmenter(cfg)
    reasm = Reassembler(cfg)
    frames = frag.fragment(encoded.payload)

    pipe = BasebandPipeline(modulation="bpsk", channel=ChannelConfig(noise_std=0.0, seed=1))
    from babelradio.core.frame import Frame, FrameHeader

    for frame in frames:
        result = pipe.run(frame.payload)
        assert result.verified
        r = reasm.offer(
            Frame(
                header=FrameHeader(
                    sequence=result.recovered_frame.sequence,
                    timestamp_ns=result.recovered_frame.timestamp_ns,
                    length=len(result.recovered_frame.payload),
                ),
                payload=result.recovered_frame.payload,
            )
        )
        if r.status == ReassemblyStatus.COMPLETE:
            rebuilt = Frame(
                header=FrameHeader(
                    sequence=0,
                    timestamp_ns=encoded.timestamp_ns,
                    length=len(r.message or b""),
                ),
                payload=r.message or b"",
            )
            decoded = ad.decode(rebuilt)
            assert decoded["type"] == 7
            assert decoded["body"] == b"structured-application-payload-xxx"
            return
    raise AssertionError("message never completed")


def test_repeated_runs_identical() -> None:
    cfg = FragmentConfig(max_payload=10)
    payload = b"deterministic-payload-bytes"
    results = []
    for _ in range(2):
        frag = Fragmenter(cfg)
        frames = frag.fragment(payload, message_id=1)
        results.append([f.payload for f in frames])
    assert results[0] == results[1]
