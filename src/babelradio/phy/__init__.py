"""babelradio-phy — modulation, demodulation, symbol and sample abstractions."""

from __future__ import annotations

from babelradio.phy.bits import (
    bits_to_bytes,
    bits_to_symbols,
    bytes_to_bits,
    symbols_to_bits,
)
from babelradio.phy.channel import ChannelConfig, SoftwareChannel
from babelradio.phy.modulation import (
    BPSK_CONSTELLATION,
    BPSKDemodulator,
    BPSKModulator,
    Demodulator,
    DigitalDemodulator,
    DigitalModulator,
    Modulator,
    QPSK_CONSTELLATION,
    QPSKDemodulator,
    QPSKModulator,
)
from babelradio.phy.samples import SampleBlock, SampleBuffer, SampleFormat

__all__ = [
    "SampleFormat",
    "SampleBlock",
    "SampleBuffer",
    "bytes_to_bits",
    "bits_to_bytes",
    "bits_to_symbols",
    "symbols_to_bits",
    "BPSK_CONSTELLATION",
    "QPSK_CONSTELLATION",
    "DigitalModulator",
    "DigitalDemodulator",
    "BPSKModulator",
    "BPSKDemodulator",
    "QPSKModulator",
    "QPSKDemodulator",
    "Modulator",
    "Demodulator",
    "ChannelConfig",
    "SoftwareChannel",
]
