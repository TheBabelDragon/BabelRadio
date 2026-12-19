"""Hardware backend adapters.

SoapySDR and other driver-backed backends live here so the core package
imports cleanly when optional hardware libraries are absent.
"""

from __future__ import annotations

__all__ = ["SoapySDRBackend"]


def __getattr__(name: str) -> object:
    if name == "SoapySDRBackend":
        from babelradio.backends.soapysdr import SoapySDRBackend

        return SoapySDRBackend
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
