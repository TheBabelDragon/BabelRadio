"""babelradio-core — device-independent radio interfaces, capabilities, configuration, lifecycle."""

from babelradio.core.backend import RadioBackend, SimulatedBackend
from babelradio.core.errors import BabelRadioError, ErrorCode
from babelradio.core.frame import Frame, FrameHeader
from babelradio.core.lifecycle import BackendState, Lifecycle
from babelradio.core.types import Capability, TimestampNs
from babelradio.core.wire import (
    WIRE_VERSION,
    crc32c,
    deserialize_frame,
    serialize_frame,
)

__all__ = [
    "RadioBackend",
    "SimulatedBackend",
    "BabelRadioError",
    "ErrorCode",
    "Frame",
    "FrameHeader",
    "BackendState",
    "Lifecycle",
    "Capability",
    "TimestampNs",
    "WIRE_VERSION",
    "crc32c",
    "serialize_frame",
    "deserialize_frame",
]
