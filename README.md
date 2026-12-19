# BabelRadio

**Hardware-independent communications substrate for RF, optical, and software-defined radio systems.**

[![CI](https://github.com/TheBabelDragon/BabelRadio/actions/workflows/ci.yml/badge.svg)](https://github.com/TheBabelDragon/BabelRadio/actions/workflows/ci.yml)

Version **0.2.0** — baseband PHY, wire-frame transport, CRC-32C integrity.

## What this is

- Canonical frames with sequence, monotonic timestamps, and content hashes
- Explicit backend lifecycle and capability discovery
- **Digital baseband PHY** — BPSK and Gray-coded QPSK over complex IQ
- **Deterministic software channel** — gain and seeded AWGN
- Versioned **wire frame** (sequence, timestamp, payload, CRC-32C) through the IQ path
- End-to-end pipeline: payload → frame → wire → modulate → channel → demodulate → CRC verify
- Typed errors; no silent decode failures

No physical radio is required for v0.2.

## Modules

| Module | Responsibility |
|--------|----------------|
| `babelradio.core` | Frames, wire serialize/deserialize, lifecycle, SimulatedBackend |
| `babelradio.phy` | SampleBlock, BPSK/QPSK, SoftwareChannel |
| `babelradio.pipeline` | End-to-end wire-frame encode → channel → CRC-verified decode |
| `babelradio.link` | Framing, sequence & timestamp tracking |
| `babelradio.protocol` | Pluggable protocol adapters |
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
