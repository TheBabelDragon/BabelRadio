# BabelRadio Architecture

**Version:** 0.1.0  
**Status:** Foundation (hardware-independent simulation)

## Purpose

BabelRadio is a hardware-independent communications substrate for RF, optical, and software-defined radio systems. It defines the contracts, frame pipeline, lifecycle, and provenance model so that future hardware backends (SDR, LoRa, Wi-Fi research, optical, ESP32-class radios, etc.) plug in without rewriting the core.

This is **not** an LTE implementation and is not coupled to any chipset.

## Design principles

1. **Hardware behind interfaces.** All physical or simulated radios implement `RadioBackend`. Deadline-critical work stays inside the backend.
2. **No silent transmission.** Transmit requires an explicit `arm(authorize_transmit=True)` and a backend that advertises `Capability.TRANSMIT`.
3. **Determinism first.** Simulated paths and record/replay produce identical canonical frames (verified by content hash).
4. **Explicit lifecycle.** States: `UNINITIALIZED → CONFIGURED → ARMED → RUNNING → STOPPED` (with `FAULTED`). Invalid transitions raise typed errors.
5. **Provenance.** Every frame carries sequence, monotonic timestamp, and a stable content hash suitable for ledgers and replay verification.
6. **No placeholder hardware.** v0.1 ships only a simulated backend. Real backends will be separate, tested modules.

## Module boundaries

| Module | Role |
|--------|------|
| `babelradio.core` | Device-independent interfaces, `Frame`, lifecycle, capabilities, typed errors, `RadioBackend`, `SimulatedBackend` |
| `babelradio.phy` | Sample/symbol abstractions (`SampleBuffer`, `SampleFormat`), modulator/demodulator interfaces |
| `babelradio.link` | Framing, `SequenceTracker`, `TimestampTracker`, `Framer` |
| `babelradio.protocol` | Pluggable `ProtocolAdapter` (encode/decode application messages ↔ frames) |
| `babelradio.identity` | `Identity`, `Authenticator` contracts (null/deny default) |
| `babelradio.net` | Packet and network-interface abstractions over frames |
| `babelradio.trace` | `TraceRecorder` / `TraceReplayer` — JSONL ledger, deterministic replay |

## Canonical frame pipeline (v0.1)

```
Application / ProtocolAdapter
        │
        ▼
   Frame (header + payload + metadata)
        │
        ▼
   Link Framer (sequence + timestamp validation)
        │
        ▼
   RadioBackend.transmit / receive
        │
        ├── SimulatedBackend  (in-process loopback)
        └── (future) HardwareBackend
        │
        ▼
   TraceRecorder  →  JSONL ledger  →  TraceReplayer
```

## Lifecycle & safety

- Transmission is impossible in `UNINITIALIZED`, `CONFIGURED`, or `STOPPED`.
- `arm(authorize_transmit=True)` is required before any `transmit`.
- Capability discovery is mandatory; missing capabilities raise `CAPABILITY_MISSING`.
- All errors are instances of `BabelRadioError` with a stable `ErrorCode` and structured `details`.

## Acceptance criteria (v0.1)

- [x] Clean install from a fresh checkout (`pip install -e .`)
- [x] Tests cover framing, sequence tracking, timestamps, lifecycle, and replay
- [x] Simulated frames traverse the complete pipeline
- [x] Recording and replay produce identical canonical frames (content-hash verified)
- [x] No physical radio hardware required
- [x] CI (pytest, mypy, ruff) on push/PR

## Future backends (out of scope for v0.1)

- SDR (SoapySDR / UHD adapters)
- LoRa / sub-GHz
- Optical / visible-light
- Wi-Fi research monitors
- ESP32 / embedded radio bridges

Each will implement `RadioBackend` and may add PHY-specific modulators without changing the core frame or lifecycle contracts.
