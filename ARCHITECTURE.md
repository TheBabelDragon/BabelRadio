# BabelRadio Architecture

**Version:** 0.3.0  
**Status:** Link reliability + protocol adapters

## Purpose

BabelRadio is a hardware-independent communications substrate for RF, optical, and software-defined radio systems. It defines the contracts, frame pipeline, lifecycle, and provenance model so that future hardware backends plug in without rewriting the core.

This is **not** an LTE implementation and is not coupled to any chipset.

## Design principles

1. **Hardware behind interfaces.** All physical or simulated radios implement `RadioBackend`.
2. **No silent transmission.** Transmit requires explicit `arm(authorize_transmit=True)`.
3. **Determinism first.** Simulated paths, record/replay, PHY modulation, and the software channel are reproducible.
4. **Explicit lifecycle.** Invalid transitions raise typed errors.
5. **Provenance.** Frames carry sequence, monotonic timestamp, and content hash.
6. **No placeholder hardware.** Digital baseband PHY and software channel only — not SDR drivers.
7. **No silent decode failures.** Corrupted payloads raise typed errors or report verified=False.

## Module boundaries

| Module | Role |
|--------|------|
| `babelradio.core` | Frames, lifecycle, capabilities, errors, backends, wire transport |
| `babelradio.phy` | SampleBlock, BPSK/QPSK, bit conversion, SoftwareChannel |
| `babelradio.pipeline` | End-to-end payload → frame → wire → modulate → channel → demod → CRC |
| `babelradio.link` | Framer, Fragmenter, Reassembler, StopAndWaitARQ |
| `babelradio.protocol` | ProtocolAdapter, PassthroughAdapter, BinaryMessageAdapter |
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

## SampleBlock & demod integrity

- `SampleBlock` always stores a **fresh tuple** of complex samples.
- Metadata on `Frame`, `SampleBlock`, and `SampleBuffer` is **recursively frozen**.
- When `expected_bits` is supplied, recovered length must match **exactly**.

## v0.3 link reliability

### Fragmentation

Payloads larger than `FragmentConfig.max_payload` are split into frames whose
payloads begin with a 14-byte big-endian header:

| Field | Size |
|-------|------|
| magic | u16 = `0xBF01` |
| message_id | u32 |
| fragment_index | u16 |
| fragment_count | u16 |
| total_length | u32 |
| chunk | remaining |

`Reassembler` is bounded (`max_incomplete`, `max_message_size`), accepts
out-of-order fragments, rejects conflicting duplicates and inconsistent headers,
and returns explicit `NEED_MORE` / `COMPLETE` / `DUPLICATE` statuses.

### Stop-and-wait ARQ

`StopAndWaitARQ` tracks a single outstanding DATA sequence. ACK/NACK are
5-byte control payloads. Timeouts are **caller-driven** via `on_timeout()` —
no background threads or wall-clock waits. Retry exhaustion raises
`ARQ_EXHAUSTED`. Actual radio transmission remains behind `RadioBackend`.

### Protocol adapters

`ProtocolAdapter` validates frames with typed errors. `PassthroughAdapter`
carries raw bytes. `BinaryMessageAdapter` encodes `{type: u16, body: bytes}`
deterministically and preserves caller-supplied sequence/timestamps.
