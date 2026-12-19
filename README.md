# BabelRadio

**Hardware-independent communications substrate for RF, optical, and software-defined radio systems.**

[![CI](https://github.com/TheBabelDragon/BabelRadio/actions/workflows/ci.yml/badge.svg)](https://github.com/TheBabelDragon/BabelRadio/actions/workflows/ci.yml)

Version **0.3.0** — link fragmentation, stop-and-wait ARQ, protocol adapters.

## What this is

- Canonical frames with sequence, monotonic timestamps, and content hashes
- Explicit backend lifecycle and capability discovery
- **Versioned wire frame** — sequence, timestamp, flags, payload + CRC-32C on the wire
- **Digital baseband PHY** — BPSK and Gray-coded QPSK over complex IQ
- **Deterministic software channel** — gain and seeded AWGN
- End-to-end pipeline: payload → frame → **serialize** → modulate → channel → demodulate → **deserialize + CRC** → frame
- Receiver reconstructs frames **exclusively** from recovered bytes (no TX side channel)
- Numeric validation: NaN/inf sample rates, IQ samples, gain, and noise rejected
- **Link fragmentation & reassembly** with bounded incomplete-message limits
- **Stop-and-wait ARQ** (caller-driven timeouts; no background timers)
- **Protocol adapters** — Passthrough and structured binary messages
- Typed errors; no silent decode failures

No physical radio is required for v0.3.

## Modules

| Module | Responsibility |
|--------|----------------|
| `babelradio.core` | Frames, wire serialize/deserialize, lifecycle, SimulatedBackend |
| `babelradio.phy` | SampleBlock, BPSK/QPSK, SoftwareChannel |
| `babelradio.pipeline` | End-to-end wire-frame encode → channel → CRC-verified decode |
| `babelradio.link` | Framing, fragmentation, stop-and-wait ARQ |
| `babelradio.protocol` | ProtocolAdapter, Passthrough, BinaryMessage |
| `babelradio.identity` | Identity & authentication contracts |
| `babelradio.net` | Packet / network abstractions |
| `babelradio.trace` | Capture, replay, provenance |

See [ARCHITECTURE.md](ARCHITECTURE.md) and [ROADMAP.md](ROADMAP.md).

## Quick start

```bash
git clone https://github.com/TheBabelDragon/BabelRadio.git
cd BabelRadio
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest -v
python examples/simulate_tx_rx.py
python examples/baseband_loopback.py
python examples/reliable_link.py
```

### Baseband loopback

```python
from babelradio.pipeline import BasebandPipeline
from babelradio.phy.channel import ChannelConfig

pipe = BasebandPipeline(
    modulation="qpsk",
    channel=ChannelConfig(gain=1.0, noise_std=0.0, seed=0),
)
result = pipe.run(b"hello baseband")
assert result.verified
assert result.recovered_frame.payload == b"hello baseband"
# sequence/timestamp recovered from the wire, not a TX side channel
assert result.recovered_frame.sequence == result.original_frame.sequence
```

## License

MIT — see [LICENSE](LICENSE).
