from __future__ import annotations

from typing import TYPE_CHECKING, Any, ClassVar, override

import pykka

from mopidy import mixer

if TYPE_CHECKING:
    from collections.abc import Mapping

    from mopidy.types import Percentage


class DummyMixer(pykka.ThreadingActor, mixer.Mixer):
    """A mixer that keeps the volume and mute state in memory.

    The volume and the mute state start as `None`, which means unknown.
    """

    name: ClassVar[str] = "dummy"

    def __init__(self, config: Mapping[str, Any]) -> None:  # noqa: ARG002
        super().__init__()
        self._volume: Percentage | None = None
        self._mute: bool | None = None

    @override
    def get_volume(self) -> Percentage | None:
        return self._volume

    @override
    def set_volume(self, volume: Percentage) -> bool:
        """Set the volume, and send the `volume_changed` mixer event."""
        self._volume = volume
        self.trigger_volume_changed(volume)
        return True

    @override
    def get_mute(self) -> bool | None:
        return self._mute

    @override
    def set_mute(self, mute: bool) -> bool:
        """Set the mute state, and send the `mute_changed` mixer event."""
        self._mute = mute
        self.trigger_mute_changed(mute)
        return True
