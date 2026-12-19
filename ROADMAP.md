# BabelRadio Roadmap

## v0.1 — Foundation (current)

- Deterministic, hardware-independent frame pipeline
- Canonical `Frame` / `FrameHeader` with sequence, monotonic timestamp, content hash
- Explicit backend lifecycle and capability discovery
- `SimulatedBackend` with loopback TX/RX
- Record / replay with identical canonical output
- Typed errors and structured diagnostics
- Module boundaries for core, phy, link, protocol, identity, net, trace
- Automated tests and GitHub Actions CI
- Example: transmit/receive simulation without physical RF

## v0.2 — Link reliability & protocol adapters

- Optional ARQ / acknowledgment hooks in link layer
- First concrete `ProtocolAdapter` (simple length-prefixed or research framing)
- Frame fragmentation / reassembly interfaces
- Expanded trace metadata (provenance tags, session IDs)

## v0.3 — First hardware backend path

- Abstract sample streaming interface in PHY
- One reference hardware or SDR adapter (still behind `RadioBackend`)
- Keep deadline-critical paths inside the backend
- Authorization and capability checks unchanged

## Later

- LoRa / sub-GHz adapter
- Optical / free-space optical research path
- Network-layer routing experiments over BabelRadio frames
- Integration with TheBabelDragon field / identity substrates
- Performance-oriented Rust core for hot paths (optional, ABI-compatible)

## Non-goals

- Full LTE / 5G protocol stack
- Claiming hardware support without a tested backend
- Coupling the core to any single chipset or OS radio API
