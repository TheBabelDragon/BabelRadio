"""Core shared types for BabelRadio."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from types import MappingProxyType
from typing import Any, NewType

# Monotonic nanoseconds since an arbitrary epoch chosen by the clock source.
# Deterministic under simulation; wall-clock under real backends.
TimestampNs = NewType("TimestampNs", int)


def freeze_metadata(value: Any) -> Any:
    """Recursively freeze dict/list structures for immutable metadata storage.

    - dict / Mapping -> MappingProxyType
    - list / tuple -> tuple
    - other values left as-is (JSON-compatible scalars expected)
    """
    if isinstance(value, Mapping):
        return MappingProxyType({k: freeze_metadata(v) for k, v in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(freeze_metadata(v) for v in value)
    return value


def thaw_metadata(value: Any) -> Any:
    """Recursively convert frozen metadata back to plain dict/list for JSON/IO."""
    if isinstance(value, Mapping):
        return {k: thaw_metadata(v) for k, v in value.items()}
    if isinstance(value, tuple):
        return [thaw_metadata(v) for v in value]
    return value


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
    STREAM_RECEIVE = "stream_receive"
    STREAM_TRANSMIT = "stream_transmit"


@dataclass(frozen=True, slots=True)
class BackendInfo:
    """Static description of a radio backend."""

    name: str
    version: str
    capabilities: frozenset[Capability]
    description: str = ""
