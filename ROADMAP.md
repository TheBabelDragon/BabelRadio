# BabelRadio Roadmap

## v0.1 — Foundation (complete)

- Deterministic frame pipeline, SimulatedBackend, record/replay, CI

## v0.2 — Baseband PHY & deterministic loopback (complete)

- SampleBlock, BPSK/QPSK, SoftwareChannel, BasebandPipeline
- Versioned wire frame + CRC-32C integrity through the IQ path
- Numeric validation (NaN/inf rejection)
- Comprehensive tests and baseband_loopback example
- Package version 0.2.0

## v0.3 — Link reliability & protocol adapters (complete)

- Deterministic fragmentation / bounded reassembly
- Stop-and-wait ARQ (caller-driven timeouts, ACK/NACK)
- ProtocolAdapter contract, PassthroughAdapter, BinaryMessageAdapter
- Fragmented messages through existing PHY + CRC wire path
- Package version 0.3.0

## v0.4 — First hardware backend path (current)

- `transmit_samples` / `receive_samples` on RadioBackend
- SoapySDRBackend (lazy import, CF32, capability discovery)
- Fake SoapySDR unit tests; optional hardware smoke tests
- Receive-only default; explicit TX authorization
- Package version 0.4.0

## v0.5 — Hardware validation & multi-device

- Sample streaming into a reference SDR/hardware adapter behind RadioBackend

## Later

- LoRa, optical, field/identity integration, optional Rust hot path

## Non-goals

- Full LTE/5G stack; claiming hardware support without a tested backend
