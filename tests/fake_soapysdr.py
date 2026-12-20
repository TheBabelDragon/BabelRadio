"""Deterministic fake SoapySDR module for unit tests (no hardware).

Install into sys.modules as 'SoapySDR' before constructing SoapySDRBackend.
"""

from __future__ import annotations

import struct
from typing import Any

SOAPY_SDR_TX = 0
SOAPY_SDR_RX = 1
SOAPY_SDR_TIMEOUT = -1
SOAPY_SDR_OVERFLOW = -2
SOAPY_SDR_UNDERFLOW = -3
SOAPY_SDR_STREAM_ERROR = -5


class StreamResult:
    def __init__(self, ret: int, flags: int = 0, timeNs: int = 0) -> None:
        self.ret = ret
        self.flags = flags
        self.timeNs = timeNs


class FakeStream:
    def __init__(self, direction: int, channel: int) -> None:
        self.direction = direction
        self.channel = channel
        self.active = False


class Device:
    """Minimal SoapySDR Device stand-in with configurable RX/TX channels."""

    fail_open = False
    num_rx = 1
    num_tx = 1
    read_behavior: str = "ok"
    write_behavior: str = "ok"
    written: list[bytes] = []
    rx_pattern_phase = 0
    provide_hw_time = False
    hw_time_ns = 1_000_000_000
    setup_rx_fail = False
    setup_tx_fail = False
    activate_fail = False

    def __init__(self, args: Any = None) -> None:
        if Device.fail_open:
            raise RuntimeError("simulated open failure")
        self.args = args
        self._rates: dict[tuple[int, int], float] = {}
        self._freqs: dict[tuple[int, int], float] = {}
        self._gains: dict[tuple[int, int], float] = {}
        self._bw: dict[tuple[int, int], float] = {}
        self._ant: dict[tuple[int, int], str] = {}
        self._streams: list[FakeStream] = []
        Device.written = []
        Device.rx_pattern_phase = 0

    @staticmethod
    def enumerate() -> list[dict[str, str]]:
        return [{"driver": "fake", "label": "FakeSDR"}]

    @staticmethod
    def unmake(dev: Any) -> None:
        pass

    def getDriver(self) -> str:
        return "fake"

    def getHardware(self) -> str:
        return "FakeSDR"

    def getNumChannels(self, direction: int) -> int:
        if direction == SOAPY_SDR_RX:
            return Device.num_rx
        return Device.num_tx

    def setSampleRate(self, direction: int, channel: int, rate: float) -> None:
        self._rates[(direction, channel)] = float(rate)

    def setFrequency(self, direction: int, channel: int, freq: float) -> None:
        self._freqs[(direction, channel)] = float(freq)

    def setBandwidth(self, direction: int, channel: int, bw: float) -> None:
        self._bw[(direction, channel)] = float(bw)

    def setGain(self, direction: int, channel: int, gain: float) -> None:
        self._gains[(direction, channel)] = float(gain)

    def setAntenna(self, direction: int, channel: int, antenna: str) -> None:
        self._ant[(direction, channel)] = str(antenna)

    def setupStream(self, direction: int, fmt: str, channels: list[int]) -> FakeStream:
        assert fmt == "CF32"
        if direction == SOAPY_SDR_RX and Device.setup_rx_fail:
            raise RuntimeError("simulated RX setup failure")
        if direction == SOAPY_SDR_TX and Device.setup_tx_fail:
            raise RuntimeError("simulated TX setup failure")
        stream = FakeStream(direction, channels[0])
        self._streams.append(stream)
        return stream

    def activateStream(self, stream: FakeStream) -> int:
        if Device.activate_fail:
            raise RuntimeError("simulated activate failure")
        stream.active = True
        return 0

    def deactivateStream(self, stream: FakeStream) -> int:
        stream.active = False
        return 0

    def closeStream(self, stream: FakeStream) -> None:
        if stream in self._streams:
            self._streams.remove(stream)

    def readStream(
        self,
        stream: FakeStream,
        buffs: list[bytearray],
        numElems: int,
        flags: int = 0,
        timeoutUs: int = 1000000,
    ) -> StreamResult:
        if not stream.active:
            return StreamResult(SOAPY_SDR_STREAM_ERROR)
        if Device.read_behavior == "timeout":
            return StreamResult(SOAPY_SDR_TIMEOUT)
        if Device.read_behavior == "overflow":
            return StreamResult(SOAPY_SDR_OVERFLOW)
        if Device.read_behavior == "error":
            return StreamResult(SOAPY_SDR_STREAM_ERROR)
        buf = buffs[0]
        for i in range(numElems):
            n = Device.rx_pattern_phase + i
            struct.pack_into("<ff", buf, i * 8, float(n), 0.5)
        Device.rx_pattern_phase += numElems
        if Device.provide_hw_time:
            return StreamResult(numElems, flags=1 << 2, timeNs=Device.hw_time_ns)
        return StreamResult(numElems, flags=0, timeNs=0)

    def writeStream(
        self,
        stream: FakeStream,
        buffs: list[bytearray],
        numElems: int,
        flags: int = 0,
        timeoutUs: int = 1000000,
    ) -> StreamResult:
        if not stream.active:
            return StreamResult(SOAPY_SDR_STREAM_ERROR)
        if Device.write_behavior == "underflow":
            return StreamResult(SOAPY_SDR_UNDERFLOW)
        if Device.write_behavior == "error":
            return StreamResult(SOAPY_SDR_STREAM_ERROR)
        data = bytes(buffs[0][: numElems * 8])
        Device.written.append(data)
        if Device.write_behavior == "short":
            return StreamResult(max(0, numElems - 1))
        return StreamResult(numElems)


def install_fake_soapysdr() -> None:
    """Register this module as sys.modules['SoapySDR']."""
    import sys
    import types

    mod = types.ModuleType("SoapySDR")
    mod.Device = Device  # type: ignore[attr-defined]
    mod.SOAPY_SDR_TX = SOAPY_SDR_TX  # type: ignore[attr-defined]
    mod.SOAPY_SDR_RX = SOAPY_SDR_RX  # type: ignore[attr-defined]
    mod.SOAPY_SDR_TIMEOUT = SOAPY_SDR_TIMEOUT  # type: ignore[attr-defined]
    mod.SOAPY_SDR_OVERFLOW = SOAPY_SDR_OVERFLOW  # type: ignore[attr-defined]
    mod.SOAPY_SDR_UNDERFLOW = SOAPY_SDR_UNDERFLOW  # type: ignore[attr-defined]
    sys.modules["SoapySDR"] = mod
    Device.fail_open = False
    Device.num_rx = 1
    Device.num_tx = 1
    Device.read_behavior = "ok"
    Device.write_behavior = "ok"
    Device.written = []
    Device.rx_pattern_phase = 0
    Device.provide_hw_time = False
    Device.hw_time_ns = 1_000_000_000
    Device.setup_rx_fail = False
    Device.setup_tx_fail = False
    Device.activate_fail = False


def uninstall_fake_soapysdr() -> None:
    import sys

    sys.modules.pop("SoapySDR", None)
