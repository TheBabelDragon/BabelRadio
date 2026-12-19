# BabelRadio

**Hardware-independent communications substrate for RF, optical, and software-defined radio systems.**

[![CI](https://github.com/TheBabelDragon/BabelRadio/actions/workflows/ci.yml/badge.svg)](https://github.com/TheBabelDragon/BabelRadio/actions/workflows/ci.yml)

Version **0.1.0** — foundational architecture, not a premature full radio stack.

## What this is

BabelRadio defines the contracts and pipeline so that radios (simulated, SDR, LoRa, optical, embedded) plug in behind a common interface:

- Canonical frames with sequence numbers, monotonic timestamps, and content hashes
- Explicit backend lifecycle and capability discovery
- Deterministic simulated backend with record/replay
- Typed errors and structured diagnostics
- Clear module boundaries for PHY, link, protocol, identity, and network layers

No physical radio is required for v0.1. No transmission occurs without an explicitly configured and authorized backend.

## Modules

| Module | Responsibility |
|--------|----------------|
| `babelradio.core` | Interfaces, frames, lifecycle, capabilities, `SimulatedBackend` |
| `babelradio.phy` | Sample/symbol abstractions |
| `babelradio.link` | Framing, sequence & timestamp tracking |
| `babelradio.protocol` | Pluggable protocol adapters |
| `babelradio.identity` | Identity & authentication contracts |
| `babelradio.net` | Packet / network interface abstractions |
| `babelradio.trace` | Capture, replay, provenance |

See [ARCHITECTURE.md](ARCHITECTURE.md) for boundaries and design rules.

## Quick start

```bash
git clone https://github.com/TheBabelDragon/BabelRadio.git
cd BabelRadio
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest -v
python examples/simulate_tx_rx.py
```

### Minimal simulation

```python
from babelradio.core.backend import SimulatedBackend
from babelradio.trace import TraceRecorder, TraceReplayer

backend = SimulatedBackend()
backend.configure()
backend.arm(authorize_transmit=True)
backend.start()

frame = backend.make_frame(b"hello")
backend.transmit(frame)
received = list(backend.receive_all())

recorder = TraceRecorder()
recorder.record_many(received)
replayer = TraceReplayer.from_string(recorder.dumps())
replayer.verify_identical(received)  # content hashes match
```

## Safety invariants

- Hardware-specific code lives only behind `RadioBackend`.
- Transmit requires `arm(authorize_transmit=True)` and a `TRANSMIT` capability.
- Lifecycle transitions are enforced; invalid states raise `BabelRadioError`.
- Record/replay is deterministic; mismatches raise `REPLAY_MISMATCH`.

## Documentation

- [ARCHITECTURE.md](ARCHITECTURE.md) — module boundaries, pipeline, acceptance criteria
- [ROADMAP.md](ROADMAP.md) — v0.1 → later milestones
- [CONTRIBUTING.md](CONTRIBUTING.md) — development and PR expectations

## License

MIT — see [LICENSE](LICENSE).
