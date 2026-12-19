"""Tests for link-layer sequence and timestamp tracking."""

import pytest

from babelradio.core.errors import BabelRadioError, ErrorCode
from babelradio.core.frame import Frame, FrameHeader
from babelradio.core.types import TimestampNs
from babelradio.link import Framer, SequenceTracker, TimestampTracker


def test_sequence_tracker_happy() -> None:
    t = SequenceTracker(start=0)
    t.observe(0)
    t.observe(1)
    t.observe(2)
    assert t.expected == 3


def test_sequence_gap() -> None:
    t = SequenceTracker(start=0)
    t.observe(0)
    with pytest.raises(BabelRadioError) as ei:
        t.observe(2)
    assert ei.value.code == ErrorCode.SEQUENCE_GAP


def test_sequence_reorder() -> None:
    t = SequenceTracker(start=0, strict=False)
    t.observe(5)
    with pytest.raises(BabelRadioError) as ei:
        t.observe(3)
    assert ei.value.code == ErrorCode.SEQUENCE_REORDER


def test_timestamp_monotonic() -> None:
    t = TimestampTracker()
    t.observe(TimestampNs(100))
    t.observe(TimestampNs(200))
    with pytest.raises(BabelRadioError) as ei:
        t.observe(TimestampNs(150))
    assert ei.value.code == ErrorCode.TIMESTAMP_REGRESSION


def test_framer_validate() -> None:
    framer = Framer()
    f0 = Frame(
        header=FrameHeader(sequence=0, timestamp_ns=TimestampNs(10), length=1),
        payload=b"a",
    )
    f1 = Frame(
        header=FrameHeader(sequence=1, timestamp_ns=TimestampNs(20), length=1),
        payload=b"b",
    )
    framer.validate(f0)
    framer.validate(f1)
