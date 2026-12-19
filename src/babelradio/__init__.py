"""BabelRadio — hardware-independent communications substrate."""

from babelradio.core.errors import BabelRadioError, ErrorCode
from babelradio.core.frame import Frame, FrameHeader
from babelradio.core.lifecycle import BackendState, Lifecycle
from babelradio.core.types import Capability, TimestampNs

__version__ = "0.1.0"

__all__ = [
    "BabelRadioError",
    "ErrorCode",
    "Frame",
    "FrameHeader",
    "BackendState",
    "Lifecycle",
    "Capability",
    "TimestampNs",
    "__version__",
]
