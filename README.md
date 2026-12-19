# BabelRadio

Hardware-independent communications substrate for RF, optical, and software-defined radio systems.

[![CI](https://github.com/TheBabelDragon/BabelRadio/actions/workflows/ci.yml/badge.svg)](https://github.com/TheBabelDragon/BabelRadio/actions/workflows/ci.yml)

Version **0.4.0** — SoapySDR sample-streaming hardware backend path.

## What this is

- Deterministic frame pipeline with sequence, timestamp, and content hash
- SimulatedBackend with explicit lifecycle and transmit authorization
- Trace record / replay for provenance
- Baseband PHY: SampleBlock, BPSK/QPSK, seeded software channel
- End-to-end pipeline: payload → frame → **serialize** → modulate → channel → demodulate → **deserialize + CRC** → frame
- Receiver reconstructs frames **exclusively** from recovered bytes (no TX side channel)
- Numeric validation: NaN/inf sample rates, IQ samples, gain, and noise rejected
- **Link fragmentation & reassembly** with bounded incomplete-message limits
- **Stop-and-wait ARQ** (caller-driven timeouts; no background timers)
- **Protocol adapters** — Passthrough and structured binary messages
- **Sample streaming** on `RadioBackend` (`transmit_samples` / `receive_samples`)
- **SoapySDR backend** (optional; receive-only by default; TX requires explicit arm)
- Typed errors; no silent decode failures

Core and simulator need no physical radio. SoapySDR is an optional hardware path.

## Modules

| Module | Responsibility |
|--------|----------------|
| `babelradio.core` | Frames, wire serialize/deserialize, lifecycle, SimulatedBackend |
| `babelradio.phy` | SampleBlock, BPSK/QPSK, SoftwareChannel |
| `babelradio.pipeline` | End-to-end wire-frame encode → channel → CRC-verified decode |
| `babelradio.link` | Framing, fragmentation, stop-and-wait ARQ |
| `babelradio.protocol` | ProtocolAdapter, Passthrough, BinaryMessage |
| `babelradio.backends` | SoapySDR IQ streaming adapter (optional dependency) |
| `babelradio.identity` | Identity & authentication contracts |
| `babelradio.net` | Packet / network abstractions |
| `babelradio.trace` | Capture, replay, provenance |

## Install

```bash
pip install -e ".[dev]"
pytest -v
python examples/simulate_tx_rx.py
python examples/baseband_loopback.py
python examples/reliable_link.py
python examples/soapy_sdr_receive.py   # requires SoapySDR + device
```

SoapySDR is **not** a core dependency. Install the SoapySDR Python binding and
device modules separately when using hardware.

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
