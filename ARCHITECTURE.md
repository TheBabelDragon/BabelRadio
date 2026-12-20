# BabelRadio Architecture

**Version:** 0.4.0  
**Status:** First hardware backend path (SoapySDR samples)

## Purpose

BabelRadio is a hardware-independent communications substrate for RF, optical,
and software-defined radio systems. The core is deterministic, testable, and
not coupled to any particular chipset or protocol stack.

This is **not** an LTE implementation and is not coupled to any chipset.

## Design principles

1. **Hardware independence.** All radio access goes through `RadioBackend`.
2. **Typed errors.** Failures raise `BabelRadioError` with stable `ErrorCode` values.
3. **Determinism first.** Simulated paths, record/replay, PHY modulation, and the software channel are reproducible.
4. **Explicit lifecycle.** Invalid transitions raise typed errors.
5. **Provenance.** Frames carry sequence, monotonic timestamp, and content hash.
6. **No placeholder hardware.** Digital baseband PHY and software channel only — not SDR drivers — until a real adapter is present.
7. **No silent decode failures.** Corrupted payloads raise typed errors or report verified=False.

## Module boundaries

| Package | Role |
|---------|------|
| `babelradio.core` | Frames, lifecycle, capabilities, errors, backends, wire transport |
| `babelradio.phy` | SampleBlock, BPSK/QPSK, bit conversion, SoftwareChannel |
| `babelradio.pipeline` | End-to-end payload → frame → wire → modulate → channel → demod → CRC |
| `babelradio.link` | Framer, Fragmenter, Reassembler, StopAndWaitARQ |
| `babelradio.protocol` | ProtocolAdapter, PassthroughAdapter, BinaryMessageAdapter |
| `babelradio.backends` | Optional hardware adapters (SoapySDR) |
| `babelradio.identity` | Identity, Authenticator |
| `babelradio.net` | Packet abstractions |
| `babelradio.trace` | TraceRecorder / TraceReplayer |

## Wire transport (v0.2)

Big-endian layout: version, sequence, timestamp_ns, length, flags, payload, CRC-32C.
Receiver rebuilds frames exclusively from recovered bytes.

## SampleBlock & demod integrity

- `SampleBlock` always stores a **fresh tuple** of complex samples.
- Metadata on `Frame`, `SampleBlock`, and `SampleBuffer` is **recursively frozen**.
- When `expected_bits` is supplied, recovered length must match **exactly**.

## v0.3 link reliability

### Fragmentation

Payloads larger than `FragmentConfig.max_payload` are split into frames whose
payloads begin with a 14-byte big-endian header (magic `0xBF01`, message_id,
fragment_index, fragment_count, total_length).

`Reassembler` is bounded (`max_incomplete`, `max_message_size`), accepts
out-of-order fragments, rejects conflicting duplicates and inconsistent headers,
and returns explicit `NEED_MORE` / `COMPLETE` / `DUPLICATE` statuses.

Chunk geometry is enforced against `max_payload`: `fragment_count` must equal
`ceil(total_length / max_payload)` (or 1 when empty). Non-final chunks must be
full size; accumulated bytes cannot exceed `total_length` or `max_message_size`.
Invalid terminal fragments clear any incomplete state for that message_id.

### Stop-and-wait ARQ

`StopAndWaitARQ` tracks a single outstanding DATA sequence. ACK/NACK are
5-byte control payloads. Timeouts are **caller-driven** via `on_timeout()` —
no background threads or wall-clock waits. Retry exhaustion raises
`ARQ_EXHAUSTED`. Actual radio transmission remains behind `RadioBackend`.

### Protocol adapters

`ProtocolAdapter` validates frames with typed errors. `PassthroughAdapter`
carries raw bytes. `BinaryMessageAdapter` encodes `{type: u16, body: bytes}`
deterministically and preserves caller-supplied sequence/timestamps.
Integer fields accept only real `int` values (no bool/float/string coercion).

## v0.4 SoapySDR sample streaming

`RadioBackend` exposes `transmit_samples(SampleBlock)` and
`receive_samples(num_samples, timeout_s=...)`.

| Capability | Meaning |
|------------|---------|
| `STREAM_RECEIVE` | IQ receive streaming |
| `STREAM_TRANSMIT` | IQ transmit streaming |

TX sample streaming requires `arm(authorize_transmit=True)`, same as frame TX.
Unauthorized TX is rejected before any driver write.

### SoapySDRBackend

- Lives in `babelradio.backends.soapysdr` — SoapySDR is imported **lazily**.
- Core `import babelradio` never requires SoapySDR.
- Device open failures raise `HARDWARE_ERROR` / `HARDWARE_UNAVAILABLE`; there is
  **no** silent fallback to `SimulatedBackend`.
- Native format: CF32 (interleaved little-endian float32 I,Q).
- Capabilities are discovered from `getNumChannels` after open.
- Receive-only is the safe default; no automatic transmission on init/start.
- Hardware smoke tests are optional and skipped unless explicitly enabled.
- No specific physical device is claimed as tested in this milestone.
