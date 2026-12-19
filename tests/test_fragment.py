"""Fragmentation and reassembly tests."""

from __future__ import annotations

import pytest

from babelradio.core.errors import BabelRadioError, ErrorCode
from babelradio.link import (
    FragmentConfig,
    Fragmenter,
    Reassembler,
    ReassemblyStatus,
)


def test_single_frame_roundtrip() -> None:
    frag = Fragmenter(FragmentConfig(max_payload=64))
    reasm = Reassembler(FragmentConfig(max_payload=64))
    frames = frag.fragment(b"hello")
    assert len(frames) == 1
    result = reasm.offer(frames[0])
    assert result.status == ReassemblyStatus.COMPLETE
    assert result.message == b"hello"


def test_empty_message() -> None:
    frag = Fragmenter()
    reasm = Reassembler()
    frames = frag.fragment(b"")
    assert len(frames) == 1
    result = reasm.offer(frames[0])
    assert result.status == ReassemblyStatus.COMPLETE
    assert result.message == b""


def test_multi_fragment_roundtrip() -> None:
    cfg = FragmentConfig(max_payload=8)
    frag = Fragmenter(cfg)
    reasm = Reassembler(cfg)
    payload = b"ABCDEFGHIJKLMNOP"
    frames = frag.fragment(payload)
    assert len(frames) == 2
    r0 = reasm.offer(frames[0])
    assert r0.status == ReassemblyStatus.NEED_MORE
    r1 = reasm.offer(frames[1])
    assert r1.status == ReassemblyStatus.COMPLETE
    assert r1.message == payload


def test_out_of_order_reassembly() -> None:
    cfg = FragmentConfig(max_payload=4)
    frag = Fragmenter(cfg)
    reasm = Reassembler(cfg)
    payload = b"01234567"
    frames = frag.fragment(payload)
    assert len(frames) == 2
    r1 = reasm.offer(frames[1])
    assert r1.status == ReassemblyStatus.NEED_MORE
    r0 = reasm.offer(frames[0])
    assert r0.status == ReassemblyStatus.COMPLETE
    assert r0.message == payload


def test_duplicate_identical_ok() -> None:
    cfg = FragmentConfig(max_payload=8)
    frag = Fragmenter(cfg)
    reasm = Reassembler(cfg)
    frames = frag.fragment(b"1234567890abcdef")
    reasm.offer(frames[0])
    dup = reasm.offer(frames[0])
    assert dup.status == ReassemblyStatus.DUPLICATE
    final = reasm.offer(frames[1])
    assert final.status == ReassemblyStatus.COMPLETE
    assert final.message == b"1234567890abcdef"


def test_duplicate_conflict() -> None:
    cfg = FragmentConfig(max_payload=8)
    frag = Fragmenter(cfg)
    reasm = Reassembler(cfg)
    frames = frag.fragment(b"1234567890abcdef")
    reasm.offer(frames[0])
    bad = bytearray(frames[0].payload)
    bad[14] ^= 0xFF
    from babelradio.core.frame import Frame

    bad_frame = Frame(header=frames[0].header, payload=bytes(bad))
    with pytest.raises(BabelRadioError) as ei:
        reasm.offer(bad_frame)
    assert ei.value.code == ErrorCode.FRAGMENT_CONFLICT


def test_message_too_large() -> None:
    cfg = FragmentConfig(max_payload=8, max_message_size=10)
    frag = Fragmenter(cfg)
    with pytest.raises(BabelRadioError) as ei:
        frag.fragment(b"x" * 11)
    assert ei.value.code == ErrorCode.MESSAGE_TOO_LARGE


def test_reassembly_limit() -> None:
    cfg = FragmentConfig(max_payload=4, max_incomplete=1)
    frag = Fragmenter(cfg)
    reasm = Reassembler(cfg)
    f1 = frag.fragment(b"abcdefgh", message_id=1)
    f2 = frag.fragment(b"ijklmnop", message_id=2)
    reasm.offer(f1[0])
    with pytest.raises(BabelRadioError) as ei:
        reasm.offer(f2[0])
    assert ei.value.code == ErrorCode.REASSEMBLY_LIMIT


def test_inconsistent_header() -> None:
    cfg = FragmentConfig(max_payload=8)
    frag = Fragmenter(cfg)
    reasm = Reassembler(cfg)
    frames = frag.fragment(b"1234567890abcdef", message_id=7)
    reasm.offer(frames[0])
    from babelradio.core.frame import Frame, FrameHeader
    from babelradio.core.types import TimestampNs
    from babelradio.link.fragment import FragmentHeader, pack_fragment_payload

    bad_h = FragmentHeader(message_id=7, fragment_index=1, fragment_count=2, total_length=99)
    payload = pack_fragment_payload(bad_h, b"xxxxxxxx")
    bad = Frame(
        header=FrameHeader(sequence=99, timestamp_ns=TimestampNs(1), length=len(payload)),
        payload=payload,
    )
    with pytest.raises(BabelRadioError) as ei:
        reasm.offer(bad)
    assert ei.value.code == ErrorCode.FRAGMENT_CONFLICT


def test_invalid_fragment_index_rejected_at_header() -> None:
    from babelradio.link.fragment import FragmentHeader

    with pytest.raises(BabelRadioError) as ei:
        FragmentHeader(message_id=0, fragment_index=5, fragment_count=2, total_length=10)
    assert ei.value.code == ErrorCode.FRAGMENT_INVALID


def test_deterministic_message_ids() -> None:
    frag = Fragmenter()
    a = frag.fragment(b"a")
    b = frag.fragment(b"b")
    from babelradio.link.fragment import unpack_fragment_payload

    ha, _ = unpack_fragment_payload(a[0].payload)
    hb, _ = unpack_fragment_payload(b[0].payload)
    assert hb.message_id == ha.message_id + 1
