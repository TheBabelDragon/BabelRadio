"""Deterministic software channel for baseband loopback simulation."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from babelradio.core.errors import BabelRadioError, ErrorCode
from babelradio.phy.samples import SampleBlock


@dataclass(frozen=True, slots=True)
class ChannelConfig:
    """Configuration for the deterministic software channel.

    gain: linear amplitude scale applied to every sample.
    noise_std: standard deviation of complex AWGN (real and imag each
               ~ N(0, noise_std/sqrt(2)) so E[|n|^2] = noise_std^2).
               0.0 disables noise.
    seed: RNG seed; identical (input, config) -> identical output.
    """

    gain: float = 1.0
    noise_std: float = 0.0
    seed: int = 0

    def __post_init__(self) -> None:
        if not isinstance(self.gain, (int, float)) or not math.isfinite(self.gain) or self.gain < 0:
            raise BabelRadioError(
                ErrorCode.CHANNEL_CONFIG,
                "gain must be a finite non-negative number",
                details={"gain": self.gain},
            )
        if (
            not isinstance(self.noise_std, (int, float))
            or not math.isfinite(self.noise_std)
            or self.noise_std < 0
        ):
            raise BabelRadioError(
                ErrorCode.CHANNEL_CONFIG,
                "noise_std must be a finite non-negative number",
                details={"noise_std": self.noise_std},
            )


class SoftwareChannel:
    """Deterministic software channel: gain + optional seeded AWGN.

    No real RF transmission. Output is fully reproducible for identical
    inputs and configuration.
    """

    def __init__(self, config: ChannelConfig | None = None) -> None:
        self._config = config or ChannelConfig()

    @property
    def config(self) -> ChannelConfig:
        return self._config

    def apply(self, block: SampleBlock) -> SampleBlock:
        """Apply gain and optional noise; preserve rate, timestamp, channel_id."""
        cfg = self._config
        rng = random.Random(cfg.seed)
        sigma = cfg.noise_std / math.sqrt(2.0) if cfg.noise_std > 0 else 0.0
        out: list[complex] = []
        for s in block.samples:
            scaled = s * cfg.gain
            if sigma > 0:
                n_re = rng.gauss(0.0, sigma)
                n_im = rng.gauss(0.0, sigma)
                scaled = complex(scaled.real + n_re, scaled.imag + n_im)
            out.append(scaled)
        meta = dict(block.metadata)
        meta["channel"] = {
            "gain": cfg.gain,
            "noise_std": cfg.noise_std,
            "seed": cfg.seed,
        }
        return SampleBlock(
            samples=tuple(out),
            sample_rate_hz=block.sample_rate_hz,
            timestamp_ns=block.timestamp_ns,
            channel_id=block.channel_id,
            metadata=meta,
        )

    def loopback(self, block: SampleBlock) -> SampleBlock:
        """Alias for clean or configured pass-through."""
        return self.apply(block)
