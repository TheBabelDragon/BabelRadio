"""babelradio-identity — identity and authentication interfaces."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class Identity:
    """Abstract identity claim."""

    id: str
    attributes: dict[str, Any]


class Authenticator(ABC):
    """Authentication interface.

    v0.1 provides the contract only. Concrete authenticators (PSK, cert,
    challenge-response, hardware root of trust) will plug in later.
    """

    @abstractmethod
    def authenticate(self, claim: Identity, evidence: bytes) -> bool:
        ...

    @abstractmethod
    def authorize_transmit(self, identity: Identity) -> bool:
        """Return True if this identity is allowed to authorize transmission."""


class NullAuthenticator(Authenticator):
    """Always-deny authenticator. Safe default."""

    def authenticate(self, claim: Identity, evidence: bytes) -> bool:
        return False

    def authorize_transmit(self, identity: Identity) -> bool:
        return False


__all__ = ["Identity", "Authenticator", "NullAuthenticator"]
