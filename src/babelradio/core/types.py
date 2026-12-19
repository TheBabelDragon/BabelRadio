"""Core shared types for BabelRadio."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import NewType

# Monotonic nanoseconds since an arbitrary epoch chosen by the clock source.
# Deterministic under simulation; wall-clock under real backends.
TimestampNs = NewType("TimestampNs", int)


class Capability(str, Enum):
    """Discoverable backend capabilities."""

    TRANSMIT = "transmit"
    RECEIVE = "receive"
    FULL_DUPLEX = "full_duplex"
    HALF_DUPLEX = "half_duplex"
    RECORD = "record"
    REPLAY = "replay"
    SIMULATED = "simulated"
    HARDWARE = "hardware"
    TIMESTAMP_MONOTONIC = "timestamp_monotonic"
    SEQUENCE_TRACKING = "sequence_tracking"


@dataclass(frozen=True, slots=True)
class BackendInfo:
    """Static description of a radio backend."""

    name: str
    version: str
    capabilities: frozenset[Capability]
    description: str = ""
