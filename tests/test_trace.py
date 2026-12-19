"""Tests for trace record and deterministic replay."""

from babelradio.core.backend import SimulatedBackend
from babelradio.core.frame import Frame
from babelradio.trace import TraceRecorder, TraceReplayer


def test_record_replay_identical() -> None:
    backend = SimulatedBackend(start_timestamp_ns=0, start_sequence=0)
    backend.configure(tick_ns=1000)
    backend.arm(authorize_transmit=True)
    backend.start()

    frames: list[Frame] = []
    for payload in [b"one", b"two", b"three"]:
        frame = backend.make_frame(payload)
        backend.transmit(frame)
        frames.append(frame)

    received = list(backend.receive_all())
    assert len(received) == 3

    recorder = TraceRecorder()
    recorder.record_many(received)

    text = recorder.dumps()
    replayer = TraceReplayer.from_string(text)
    replayer.verify_identical(received)

    # Second pass also identical
    replayer2 = TraceReplayer.from_string(text)
    assert [f.content_hash() for f in replayer2] == [f.content_hash() for f in received]


def test_replay_from_list() -> None:
    backend = SimulatedBackend()
    backend.configure()
    backend.arm()
    backend.start()
    f = backend.inject(b"data")

    recorder = TraceRecorder()
    recorder.record(f)
    replayer = TraceReplayer(recorder.frames())
    out = replayer.next_frame()
    assert out is not None
    assert out.content_hash() == f.content_hash()
    assert replayer.next_frame() is None
