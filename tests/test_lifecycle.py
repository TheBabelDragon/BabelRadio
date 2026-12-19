"""Tests for backend lifecycle."""

import pytest

from babelradio.core.errors import BabelRadioError, ErrorCode
from babelradio.core.lifecycle import BackendState, Lifecycle


def test_happy_path() -> None:
    lc = Lifecycle()
    assert lc.state == BackendState.UNINITIALIZED
    lc.transition(BackendState.CONFIGURED)
    lc.transition(BackendState.ARMED)
    lc.transition(BackendState.RUNNING)
    lc.transition(BackendState.STOPPED)
    lc.transition(BackendState.UNINITIALIZED)


def test_invalid_transition() -> None:
    lc = Lifecycle()
    with pytest.raises(BabelRadioError) as ei:
        lc.transition(BackendState.RUNNING)
    assert ei.value.code == ErrorCode.INVALID_STATE


def test_require() -> None:
    lc = Lifecycle()
    lc.transition(BackendState.CONFIGURED)
    lc.require(BackendState.CONFIGURED)
    with pytest.raises(BabelRadioError):
        lc.require(BackendState.RUNNING)
