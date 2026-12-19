"""Stop-and-wait ARQ tests (caller-driven timeouts)."""

from __future__ import annotations

import pytest

from babelradio.core.errors import BabelRadioError, ErrorCode
from babelradio.core.frame import Frame, FrameHeader
from babelradio.core.types import TimestampNs
from babelradio.link import ARQConfig, ARQState, StopAndWaitARQ, pack_ack


def _data(seq: int = 0, payload: bytes = b"data") -> Frame:
    return Frame(
        header=FrameHeader(sequence=seq, timestamp_ns=TimestampNs(seq + 1), length=len(payload)),
        payload=payload,
    )


def test_happy_ack_path() -> None:
    arq = StopAndWaitARQ()
    frame = _data(3)
    out = arq.begin_send(frame)
    assert out is frame
    assert arq.state == ARQState.WAITING_ACK
    assert arq.outstanding_sequence == 3
    arq.on_ack(pack_ack(3))
    assert arq.state == ARQState.IDLE
    assert arq.outstanding_sequence is None


def test_nack_retry_then_ack() -> None:
    arq = StopAndWaitARQ(ARQConfig(max_retries=2))
    frame = _data(1)
    arq.begin_send(frame)
    retried = arq.on_nack(pack_ack(1, nack=True))
    assert retried is frame
    assert arq.retries == 1
    assert arq.state == ARQState.WAITING_ACK
    arq.on_ack(pack_ack(1))
    assert arq.state == ARQState.IDLE


def test_timeout_retry() -> None:
    arq = StopAndWaitARQ(ARQConfig(max_retries=1))
    frame = _data(5)
    arq.begin_send(frame)
    retried = arq.on_timeout()
    assert retried is frame
    assert arq.retries == 1
    arq.on_ack(pack_ack(5))
    assert arq.state == ARQState.IDLE


def test_retry_exhaustion() -> None:
    arq = StopAndWaitARQ(ARQConfig(max_retries=0))
    arq.begin_send(_data(0))
    with pytest.raises(BabelRadioError) as ei:
        arq.on_timeout()
    assert ei.value.code == ErrorCode.ARQ_EXHAUSTED
    assert arq.state == ARQState.FAILED


def test_stale_ack() -> None:
    arq = StopAndWaitARQ()
    arq.begin_send(_data(2))
    with pytest.raises(BabelRadioError) as ei:
        arq.on_ack(pack_ack(9))
    assert ei.value.code == ErrorCode.ARQ_STALE


def test_duplicate_ack_while_idle() -> None:
    arq = StopAndWaitARQ()
    arq.begin_send(_data(0))
    arq.on_ack(pack_ack(0))
    with pytest.raises(BabelRadioError) as ei:
        arq.on_ack(pack_ack(0))
    assert ei.value.code == ErrorCode.ARQ_STALE


def test_cannot_begin_while_waiting() -> None:
    arq = StopAndWaitARQ()
    arq.begin_send(_data(0))
    with pytest.raises(BabelRadioError) as ei:
        arq.begin_send(_data(1))
    assert ei.value.code == ErrorCode.INVALID_STATE


def test_make_ack_frame() -> None:
    arq = StopAndWaitARQ()
    ack = arq.make_ack_frame(7)
    assert ack.payload == pack_ack(7)
    nack = arq.make_ack_frame(7, nack=True)
    assert nack.payload == pack_ack(7, nack=True)


def test_events_recorded() -> None:
    arq = StopAndWaitARQ(ARQConfig(max_retries=1))
    arq.begin_send(_data(4))
    arq.on_timeout()
    arq.on_ack(pack_ack(4))
    kinds = [e.kind for e in arq.events]
    assert "send_data" in kinds
    assert "timeout_retry" in kinds
    assert "ack" in kinds
