# BabelRadio Architecture

**Version:** 0.2.0  
**Status:** Baseband PHY + deterministic loopback

## Purpose

BabelRadio is a hardware-independent communications substrate for RF, optical, and software-defined radio systems. It defines the contracts, frame pipeline, lifecycle, and provenance model so that future hardware backends plug in without rewriting the core.

This is **not** an LTE implementation and is not coupled to any chipset.

## Design principles

1. **Hardware behind interfaces.** All physical or simulated radios implement `RadioBackend`.
2. **No silent transmission.** Transmit requires explicit `arm(authorize_transmit=True)`.
3. **Determinism first.** Simulated paths, record/replay, PHY modulation, and the software channel are reproducible.
4. **Explicit lifecycle.** Invalid transitions raise typed errors.
5. **Provenance.** Frames carry sequence, monotonic timestamp, and content hash.
6. **No placeholder hardware.** v0.2 adds digital baseband PHY and a deterministic software channel, not SDR drivers.
7. **No silent decode failures.** Corrupted payloads raise typed errors or report verified=False.

## Module boundaries

| Module | Role |
|--------|------|
| `babelradio.core` | Frames, lifecycle, capabilities, errors, backends, wire transport |
| `babelradio.phy` | SampleBlock, BPSK/QPSK, bit conversion, SoftwareChannel |
| `babelradio.pipeline` | End-to-end payload → frame → wire → modulate → channel → demod → CRC |
| `babelradio.link` | Framer, SequenceTracker, TimestampTracker |
| `babelradio.protocol` | ProtocolAdapter |
| `babelradio.identity` | Identity, Authenticator |
| `babelradio.net` | Packet abstractions |
| `babelradio.trace` | TraceRecorder / TraceReplayer |

## Wire frame format (v1)

Big-endian layout:

| Field | Size | Notes |
|-------|------|-------|
| version | u8 | `1` |
| sequence | u64 | |
| timestamp_ns | u64 | monotonic |
| payload_length | u32 | |
| flags | u32 | |
| payload | N bytes | |
| crc32c | u32 | CRC-32C (Castagnoli) over all preceding bytes |

The receiver reconstructs a `Frame` **only** from demodulated bytes via `deserialize_frame`. The original TX `Frame` object is never used as a side channel.

## v0.2 baseband path

```
Payload bytes
        │
        ▼
   Frame (sequence, timestamp, flags, payload)
        │
        ▼
   Wire serialize + CRC-32C
        │
        ▼
   PHY encode (BPSK or QPSK Gray constellation)
        │
        ▼
   SampleBlock (complex IQ + rate + timestamp + channel_id)
        │
        ▼
   SoftwareChannel (gain + optional seeded AWGN)
        │
        ▼
   PHY decode → recovered wire bytes
        │
        ▼
   Wire deserialize + CRC verify → Frame
```

## QPSK constellation (Gray coded)

| Bits | I     | Q     |
|------|-------|-------|
| 00   | +1/√2 | +1/√2 |
| 01   | −1/√2 | +1/√2 |
| 11   | −1/√2 | −1/√2 |
| 10   | +1/√2 | −1/√2 |

BPSK: 0 → +1+0j, 1 → −1+0j.

## SampleBlock & demod integrity

- `SampleBlock` always stores a **fresh tuple** of complex samples. Caller-owned
  lists are normalized and discarded; every element is validated for NaN/inf
  after conversion (no early exit).
- Metadata on `Frame`, `SampleBlock`, and `SampleBuffer` is **recursively
  frozen** (`MappingProxyType` for dicts, tuples for lists). Callers cannot
  mutate nested structures through the returned reference; input objects are
  also isolated. `Frame.to_dict()` thaws metadata to plain dict/list trees for
  JSON-compatible trace/replay.
- When `expected_bits` (or `expected_bytes`) is supplied to a demodulator, the
  recovered bit count must match **exactly**. Excess symbols are rejected —
  never silently truncated.

## Acceptance (v0.2)

- [x] BPSK and QPSK round-trips
- [x] Deterministic software channel
- [x] End-to-end pipeline with sequence/timestamp preservation
- [x] Explicit errors on corruption / incomplete symbols
- [x] Identical results for repeated runs with the same seed
- [x] Example baseband_loopback.py
- [x] SampleBlock immutability and strict expected-length demod
