"""Run core with dummy playback in extension tests."""

from ._backend import DummyBackend, DummyBackendProxy
from ._mixer import DummyMixer
from ._playback import DummyPlayback
from ._server import DummyServer

__all__ = [
    "DummyBackend",
    "DummyBackendProxy",
    "DummyMixer",
    "DummyPlayback",
    "DummyServer",
]
