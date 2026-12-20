"""SoapySDR sample-streaming backend.

SoapySDR is imported lazily. Installing BabelRadio does not require SoapySDR;
hardware support is optional and fails with typed errors when the driver is
absent or a device cannot be opened.

This backend does not claim any specific physical device was tested.
Receive-only is the safe default; TX requires arm(authorize_transmit=True).
"""

from __future__ import annotations

import contextlib
import math
import struct
import time
from typing import Any

from babelradio.core.backend import RadioBackend
from babelradio.core.errors import BabelRadioError, ErrorCode
from babelradio.core.frame import Frame
from babelradio.core.types import BackendInfo, Capability, TimestampNs
from babelradio.phy.samples import SampleBlock

_SOAPY_RX = 1
_SOAPY_TX = 0
_SOAPY_CF32 = "CF32"
_SOAPY_TIMEOUT = -1
_SOAPY_OVERFLOW = -2
_SOAPY_UNDERFLOW = -3
_SOAPY_CORRUPTION = -4
_SOAPY_STREAM_ERROR = -5
_SOAPY_HAS_TIME = 1 << 2


def _import_soapysdr() -> Any:
    """Import SoapySDR or raise HARDWARE_UNAVAILABLE."""
    try:
        import SoapySDR  # type: ignore[import-not-found]
    except ImportError as exc:
        raise BabelRadioError(
            ErrorCode.HARDWARE_UNAVAILABLE,
            "SoapySDR Python package is not installed; "
            "install SoapySDR separately for hardware support",
            details={"hint": "pip install SoapySDR  (or system package)"},
            cause=exc,
        ) from exc
    return SoapySDR


def complex_to_cf32_bytes(samples: tuple[complex, ...]) -> bytes:
    """Pack complex samples as interleaved little-endian float32 I,Q (CF32)."""
    parts: list[bytes] = []
    for s in samples:
        parts.append(struct.pack("<ff", float(s.real), float(s.imag)))
    return b"".join(parts)


def cf32_bytes_to_complex(data: bytes) -> tuple[complex, ...]:
    """Unpack interleaved little-endian float32 I,Q into complex samples."""
    if len(data) % 8 != 0:
        raise BabelRadioError(
            ErrorCode.STREAM_ERROR,
            "CF32 buffer length must be a multiple of 8 bytes",
            details={"length": len(data)},
        )
    n = len(data) // 8
    out: list[complex] = []
    for i in range(n):
        re, im = struct.unpack_from("<ff", data, i * 8)
        out.append(complex(re, im))
    return tuple(out)


class SoapySDRConfig:
    """Configuration for a SoapySDR device session."""

    def __init__(
        self,
        *,
        args: str | dict[str, str] | None = None,
        rx_channel: int = 0,
        tx_channel: int = 0,
        sample_rate_hz: float = 1_000_000.0,
        center_freq_hz: float = 100e6,
        bandwidth_hz: float | None = None,
        rx_gain_db: float | None = None,
        tx_gain_db: float | None = None,
        rx_antenna: str | None = None,
        tx_antenna: str | None = None,
        stream_format: str = _SOAPY_CF32,
    ) -> None:
        self.args = args if args is not None else ""
        self.rx_channel = int(rx_channel)
        self.tx_channel = int(tx_channel)
        self.sample_rate_hz = float(sample_rate_hz)
        self.center_freq_hz = float(center_freq_hz)
        self.bandwidth_hz = float(bandwidth_hz) if bandwidth_hz is not None else None
        self.rx_gain_db = float(rx_gain_db) if rx_gain_db is not None else None
        self.tx_gain_db = float(tx_gain_db) if tx_gain_db is not None else None
        self.rx_antenna = rx_antenna
        self.tx_antenna = tx_antenna
        self.stream_format = stream_format
        if self.sample_rate_hz <= 0 or not math.isfinite(self.sample_rate_hz):
            raise BabelRadioError(
                ErrorCode.CONFIG_INVALID,
                "sample_rate_hz must be a finite positive number",
                details={"sample_rate_hz": self.sample_rate_hz},
            )
        if self.rx_channel < 0 or self.tx_channel < 0:
            raise BabelRadioError(
                ErrorCode.CONFIG_INVALID,
                "channel indices must be non-negative",
                details={"rx_channel": self.rx_channel, "tx_channel": self.tx_channel},
            )
        if self.stream_format != _SOAPY_CF32:
            raise BabelRadioError(
                ErrorCode.CONFIG_INVALID,
                "only CF32 stream format is supported in v0.4",
                details={"stream_format": self.stream_format},
            )


class SoapySDRBackend(RadioBackend):
    """RadioBackend adapter over a SoapySDR Device for IQ sample streaming.

    Frame-level transmit/receive are not supported (SoapySDR is sample-oriented).
    Capabilities are discovered from the opened device and only advertised when
    the corresponding stream was successfully set up.
    """

    def __init__(self, config: SoapySDRConfig | None = None) -> None:
        super().__init__()
        self._config = config or SoapySDRConfig()
        self._SoapySDR: Any = None
        self._device: Any = None
        self._rx_stream: Any = None
        self._tx_stream: Any = None
        self._caps: frozenset[Capability] = frozenset({Capability.HARDWARE})
        self._device_driver: str = ""
        self._device_label: str = ""
        self._n_rx = 0
        self._n_tx = 0

    def info(self) -> BackendInfo:
        return BackendInfo(
            name="soapysdr",
            version="0.4.0",
            capabilities=self._caps,
            description=(
                "SoapySDR backend"
                + (f" ({self._device_driver})" if self._device_driver else "")
                + (f" — {self._device_label}" if self._device_label else "")
            ),
        )

    def _apply_config(self, **kwargs: object) -> None:
        cfg = self._config
        for key in (
            "args",
            "rx_channel",
            "tx_channel",
            "sample_rate_hz",
            "center_freq_hz",
            "bandwidth_hz",
            "rx_gain_db",
            "tx_gain_db",
            "rx_antenna",
            "tx_antenna",
            "stream_format",
        ):
            if key in kwargs:
                setattr(cfg, key, kwargs[key])
        self._config = SoapySDRConfig(
            args=cfg.args,
            rx_channel=cfg.rx_channel,
            tx_channel=cfg.tx_channel,
            sample_rate_hz=cfg.sample_rate_hz,
            center_freq_hz=cfg.center_freq_hz,
            bandwidth_hz=cfg.bandwidth_hz,
            rx_gain_db=cfg.rx_gain_db,
            tx_gain_db=cfg.tx_gain_db,
            rx_antenna=cfg.rx_antenna,
            tx_antenna=cfg.tx_antenna,
            stream_format=cfg.stream_format,
        )
        self._open_device()

    def _on_start(self) -> None:
        self._activate_streams()

    def _on_stop(self) -> None:
        self._deactivate_streams()

    def _on_reset(self) -> None:
        self._close_all()

    def _open_device(self) -> None:
        self._close_all()
        SoapySDR = _import_soapysdr()
        self._SoapySDR = SoapySDR
        args = self._config.args
        try:
            if isinstance(args, dict):
                self._device = SoapySDR.Device(args)
            else:
                self._device = SoapySDR.Device(str(args))
        except BabelRadioError:
            raise
        except Exception as exc:
            self._device = None
            raise BabelRadioError(
                ErrorCode.HARDWARE_ERROR,
                f"failed to open SoapySDR device: {exc}",
                details={"args": repr(args)},
                cause=exc if isinstance(exc, Exception) else None,
            ) from exc

        try:
            self._device_driver = str(self._device.getDriver() or "")
            self._device_label = str(self._device.getHardware() or "")
        except Exception:
            self._device_driver = ""
            self._device_label = ""

        try:
            self._n_rx = int(self._device.getNumChannels(_SOAPY_RX))
        except Exception:
            self._n_rx = 0
        try:
            self._n_tx = int(self._device.getNumChannels(_SOAPY_TX))
        except Exception:
            self._n_tx = 0

        if self._n_rx > 0 and self._config.rx_channel >= self._n_rx:
            self._close_all()
            raise BabelRadioError(
                ErrorCode.CONFIG_INVALID,
                "rx_channel out of range for device",
                details={"rx_channel": self._config.rx_channel, "n_rx": self._n_rx},
            )
        if self._n_tx > 0 and self._config.tx_channel >= self._n_tx:
            self._close_all()
            raise BabelRadioError(
                ErrorCode.CONFIG_INVALID,
                "tx_channel out of range for device",
                details={"tx_channel": self._config.tx_channel, "n_tx": self._n_tx},
            )

        if self._n_rx > 0:
            self._configure_channel(_SOAPY_RX, self._config.rx_channel, is_tx=False)
        if self._n_tx > 0:
            self._configure_channel(_SOAPY_TX, self._config.tx_channel, is_tx=True)

        self._setup_streams()

    def _configure_channel(self, direction: int, channel: int, *, is_tx: bool) -> None:
        assert self._device is not None
        cfg = self._config
        try:
            self._device.setSampleRate(direction, channel, cfg.sample_rate_hz)
            self._device.setFrequency(direction, channel, cfg.center_freq_hz)
            if cfg.bandwidth_hz is not None:
                self._device.setBandwidth(direction, channel, cfg.bandwidth_hz)
            gain = cfg.tx_gain_db if is_tx else cfg.rx_gain_db
            if gain is not None:
                self._device.setGain(direction, channel, gain)
            antenna = cfg.tx_antenna if is_tx else cfg.rx_antenna
            if antenna is not None:
                self._device.setAntenna(direction, channel, antenna)
        except BabelRadioError:
            raise
        except Exception as exc:
            self._close_all()
            raise BabelRadioError(
                ErrorCode.HARDWARE_ERROR,
                f"failed to configure SoapySDR channel: {exc}",
                details={"direction": direction, "channel": channel},
                cause=exc if isinstance(exc, Exception) else None,
            ) from exc

    def _setup_streams(self) -> None:
        assert self._device is not None
        fmt = self._config.stream_format
        caps: set[Capability] = {Capability.HARDWARE}

        if self._n_rx > 0:
            try:
                self._rx_stream = self._device.setupStream(
                    _SOAPY_RX, fmt, [self._config.rx_channel]
                )
            except Exception as exc:
                self._close_all()
                raise BabelRadioError(
                    ErrorCode.STREAM_ERROR,
                    f"failed to setup SoapySDR RX stream: {exc}",
                    cause=exc if isinstance(exc, Exception) else None,
                ) from exc
            caps.add(Capability.STREAM_RECEIVE)
            caps.add(Capability.RECEIVE)

        if self._n_tx > 0:
            try:
                self._tx_stream = self._device.setupStream(
                    _SOAPY_TX, fmt, [self._config.tx_channel]
                )
            except Exception as exc:
                self._close_all()
                raise BabelRadioError(
                    ErrorCode.STREAM_ERROR,
                    f"failed to setup SoapySDR TX stream: {exc}",
                    cause=exc if isinstance(exc, Exception) else None,
                ) from exc
            caps.add(Capability.STREAM_TRANSMIT)
            caps.add(Capability.TRANSMIT)

        if self._rx_stream is not None and self._tx_stream is not None:
            caps.add(Capability.FULL_DUPLEX)
        elif self._rx_stream is not None or self._tx_stream is not None:
            caps.add(Capability.HALF_DUPLEX)

        self._caps = frozenset(caps)

    def _activate_streams(self) -> None:
        assert self._device is not None
        activated: list[Any] = []
        try:
            if self._rx_stream is not None:
                self._device.activateStream(self._rx_stream)
                activated.append(self._rx_stream)
            if self._tx_stream is not None:
                self._device.activateStream(self._tx_stream)
                activated.append(self._tx_stream)
        except Exception as exc:
            for stream in activated:
                with contextlib.suppress(Exception):
                    self._device.deactivateStream(stream)
            self._close_all()
            raise BabelRadioError(
                ErrorCode.STREAM_ERROR,
                f"failed to activate SoapySDR stream: {exc}",
                cause=exc if isinstance(exc, Exception) else None,
            ) from exc

    def _deactivate_streams(self) -> None:
        if self._device is None:
            return
        for stream in (self._rx_stream, self._tx_stream):
            if stream is None:
                continue
            with contextlib.suppress(Exception):
                self._device.deactivateStream(stream)

    def _close_all(self) -> None:
        if self._device is not None:
            self._deactivate_streams()
            for stream in (self._rx_stream, self._tx_stream):
                if stream is None:
                    continue
                with contextlib.suppress(Exception):
                    self._device.closeStream(stream)
            try:
                SoapySDR = self._SoapySDR
                if SoapySDR is not None and hasattr(SoapySDR, "Device"):
                    unmake = getattr(SoapySDR.Device, "unmake", None)
                    if callable(unmake):
                        unmake(self._device)
            except Exception:
                pass
        self._rx_stream = None
        self._tx_stream = None
        self._device = None
        self._n_rx = 0
        self._n_tx = 0
        self._device_driver = ""
        self._device_label = ""
        self._caps = frozenset({Capability.HARDWARE})

    def _do_transmit(self, frame: Frame) -> None:
        raise BabelRadioError(
            ErrorCode.NOT_IMPLEMENTED,
            "SoapySDRBackend does not support frame-level transmit; use transmit_samples",
        )

    def _do_receive(self) -> Frame | None:
        raise BabelRadioError(
            ErrorCode.NOT_IMPLEMENTED,
            "SoapySDRBackend does not support frame-level receive; use receive_samples",
        )

    def _map_stream_status(self, sr: Any) -> int:
        ret = getattr(sr, "ret", sr)
        if isinstance(ret, int):
            if ret >= 0:
                return ret
            if ret == _SOAPY_TIMEOUT:
                raise BabelRadioError(ErrorCode.STREAM_TIMEOUT, "SoapySDR stream timeout")
            if ret == _SOAPY_OVERFLOW:
                raise BabelRadioError(ErrorCode.STREAM_OVERFLOW, "SoapySDR RX overflow")
            if ret == _SOAPY_UNDERFLOW:
                raise BabelRadioError(ErrorCode.STREAM_UNDERFLOW, "SoapySDR TX underflow")
            raise BabelRadioError(
                ErrorCode.STREAM_ERROR,
                f"SoapySDR stream error code {ret}",
                details={"ret": ret},
            )
        try:
            return int(ret)
        except Exception as exc:
            raise BabelRadioError(
                ErrorCode.STREAM_ERROR,
                f"unexpected SoapySDR stream result: {sr!r}",
                cause=exc if isinstance(exc, Exception) else None,
            ) from exc

    def _timestamp_from_stream_result(
        self, sr: Any, num_read: int
    ) -> tuple[TimestampNs, dict[str, Any]]:
        """Extract hardware timestamp when valid; otherwise monotonic fallback.

        Hardware timestamps are used only when SoapySDR reports HAS_TIME.
        Fallback uses time.monotonic_ns() and is never labeled as hardware.
        ``num_read`` is unused for timestamp synthesis (sample-duration is not
        treated as wall/monotonic time).
        """
        del num_read  # not used for fallback clock — avoid duration synthesis
        flags = int(getattr(sr, "flags", 0) or 0)
        time_ns = getattr(sr, "timeNs", None)
        has_time = bool(flags & _SOAPY_HAS_TIME) and time_ns is not None
        meta: dict[str, Any] = {
            "backend": "soapysdr",
            "driver": self._device_driver,
            "center_freq_hz": self._config.center_freq_hz,
            "format": _SOAPY_CF32,
            "stream_flags": flags,
        }
        if has_time:
            meta["timestamp_source"] = "hardware"
            meta["timestamp_valid"] = True
            return TimestampNs(int(time_ns or 0)), meta
        # Host monotonic clock — explicitly not hardware-sourced.
        meta["timestamp_source"] = "monotonic_fallback"
        meta["timestamp_valid"] = False
        return TimestampNs(time.monotonic_ns()), meta

    def _validate_tx_block(self, block: SampleBlock) -> None:
        if abs(block.sample_rate_hz - self._config.sample_rate_hz) > 1e-3:
            raise BabelRadioError(
                ErrorCode.CONFIG_INVALID,
                "TX SampleBlock sample_rate_hz does not match device configuration",
                details={
                    "block_rate": block.sample_rate_hz,
                    "device_rate": self._config.sample_rate_hz,
                },
            )
        try:
            ch = int(block.channel_id)
        except (TypeError, ValueError):
            ch = None
        if ch is not None and ch != self._config.tx_channel:
            raise BabelRadioError(
                ErrorCode.CONFIG_INVALID,
                "TX SampleBlock channel_id does not match configured tx_channel",
                details={
                    "channel_id": block.channel_id,
                    "tx_channel": self._config.tx_channel,
                },
            )
        for i, s in enumerate(block.samples):
            if not (math.isfinite(s.real) and math.isfinite(s.imag)):
                raise BabelRadioError(
                    ErrorCode.INVALID_SAMPLE,
                    f"TX sample {i} contains NaN or infinity",
                    details={"index": i, "real": s.real, "imag": s.imag},
                )

    def _do_receive_samples(
        self,
        num_samples: int,
        *,
        timeout_s: float | None = None,
    ) -> SampleBlock | None:
        if self._rx_stream is None or self._device is None:
            raise BabelRadioError(
                ErrorCode.CAPABILITY_MISSING,
                "RX stream not available on this device",
            )
        timeout_us = int((timeout_s if timeout_s is not None else 1.0) * 1e6)
        buf = bytearray(num_samples * 8)
        try:
            sr = self._device.readStream(
                self._rx_stream, [buf], num_samples, timeoutUs=timeout_us
            )
        except BabelRadioError:
            raise
        except Exception as exc:
            raise BabelRadioError(
                ErrorCode.DRIVER_ERROR,
                f"SoapySDR readStream failed: {exc}",
                cause=exc if isinstance(exc, Exception) else None,
            ) from exc

        try:
            n = self._map_stream_status(sr)
        except BabelRadioError as err:
            if err.code == ErrorCode.STREAM_TIMEOUT:
                return None
            raise

        if n == 0:
            return None
        data = bytes(buf[: n * 8])
        samples = cf32_bytes_to_complex(data)
        ts, meta = self._timestamp_from_stream_result(sr, n)
        return SampleBlock(
            samples=samples,
            sample_rate_hz=self._config.sample_rate_hz,
            timestamp_ns=ts,
            channel_id=str(self._config.rx_channel),
            metadata=meta,
        )

    def _do_transmit_samples(self, block: SampleBlock) -> None:
        if self._tx_stream is None or self._device is None:
            raise BabelRadioError(
                ErrorCode.CAPABILITY_MISSING,
                "TX stream not available on this device",
            )
        self._validate_tx_block(block)
        buf = complex_to_cf32_bytes(block.samples)
        mv = bytearray(buf)
        try:
            sr = self._device.writeStream(
                self._tx_stream, [mv], block.num_samples, timeoutUs=1_000_000
            )
        except BabelRadioError:
            raise
        except Exception as exc:
            raise BabelRadioError(
                ErrorCode.DRIVER_ERROR,
                f"SoapySDR writeStream failed: {exc}",
                cause=exc if isinstance(exc, Exception) else None,
            ) from exc
        n = self._map_stream_status(sr)
        if n != block.num_samples:
            raise BabelRadioError(
                ErrorCode.STREAM_ERROR,
                "short write on SoapySDR TX stream",
                details={"wrote": n, "expected": block.num_samples},
            )


def list_soapy_devices() -> list[dict[str, str]]:
    """Enumerate SoapySDR devices. Requires SoapySDR installed."""
    SoapySDR = _import_soapysdr()
    try:
        results = SoapySDR.Device.enumerate()
    except Exception as exc:
        raise BabelRadioError(
            ErrorCode.HARDWARE_ERROR,
            f"SoapySDR enumerate failed: {exc}",
            cause=exc if isinstance(exc, Exception) else None,
        ) from exc
    out: list[dict[str, str]] = []
    for r in results:
        try:
            out.append({str(k): str(v) for k, v in dict(r).items()})
        except Exception:
            out.append({"repr": repr(r)})
    return out
