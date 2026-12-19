"""Explicit backend lifecycle states and transitions."""

from __future__ import annotations

from enum import Enum

from babelradio.core.errors import BabelRadioError, ErrorCode


class BackendState(str, Enum):
    """Lifecycle states for a radio backend.

    Transitions are deliberate. No transmission is possible until ARMED
    and the backend has been explicitly authorized.
    """

    UNINITIALIZED = "uninitialized"
    CONFIGURED = "configured"
    ARMED = "armed"
    RUNNING = "running"
    STOPPED = "stopped"
    FAULTED = "faulted"


# Allowed transitions: from_state -> set of to_states
_ALLOWED: dict[BackendState, frozenset[BackendState]] = {
    BackendState.UNINITIALIZED: frozenset({BackendState.CONFIGURED, BackendState.FAULTED}),
    BackendState.CONFIGURED: frozenset(
        {BackendState.ARMED, BackendState.UNINITIALIZED, BackendState.FAULTED}
    ),
    BackendState.ARMED: frozenset(
        {BackendState.RUNNING, BackendState.CONFIGURED, BackendState.FAULTED}
    ),
    BackendState.RUNNING: frozenset({BackendState.STOPPED, BackendState.FAULTED}),
    BackendState.STOPPED: frozenset(
        {
            BackendState.ARMED,
            BackendState.CONFIGURED,
            BackendState.UNINITIALIZED,
            BackendState.FAULTED,
        }
    ),
    BackendState.FAULTED: frozenset({BackendState.UNINITIALIZED}),
}


class Lifecycle:
    """State machine enforcing valid backend lifecycle transitions."""

    def __init__(self, initial: BackendState = BackendState.UNINITIALIZED) -> None:
        self._state = initial

    @property
    def state(self) -> BackendState:
        return self._state

    def can_transition(self, to: BackendState) -> bool:
        return to in _ALLOWED.get(self._state, frozenset())

    def transition(self, to: BackendState) -> None:
        if not self.can_transition(to):
            raise BabelRadioError(
                ErrorCode.INVALID_STATE,
                f"cannot transition from {self._state.value} to {to.value}",
                details={"from": self._state.value, "to": to.value},
            )
        self._state = to

    def require(self, *allowed: BackendState) -> None:
        if self._state not in allowed:
            raise BabelRadioError(
                ErrorCode.INVALID_STATE,
                f"required state in {[s.value for s in allowed]}, current={self._state.value}",
                details={"current": self._state.value, "required": [s.value for s in allowed]},
            )
