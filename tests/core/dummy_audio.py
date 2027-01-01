"""A dummy audio actor for use in tests.

This class implements the audio API in the simplest way possible. Only
`test_playback.py` uses it. Other tests use `mopidy.testing`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast, override

import pykka

from mopidy.audio._api import Audio
from mopidy.audio._listener import AudioListener
from mopidy.types import DurationMs, PlaybackState

if TYPE_CHECKING:
    from collections.abc import Callable

    from mopidy._lib.gi import Gst
    from mopidy.config import Config
    from mopidy.mixer import MixerProxy


def create_proxy(
    config: Config | None = None, mixer: MixerProxy | None = None
) -> pykka.ActorProxy[DummyAudio]:
    return DummyAudio.start(config, mixer).proxy()


# TODO: reset position on track change?
class DummyAudio(Audio, pykka.ThreadingActor):
    def __init__(
        self, config: Config | None = None, mixer: MixerProxy | None = None
    ) -> None:
        super().__init__()
        self.state = PlaybackState.STOPPED
        self._position = DurationMs(0)
        self._source_setup_callback: Callable[[Gst.Element], None] | None = None
        self._about_to_finish_callback: Callable[[], None] | None = None
        self._uri: str | None = None
        self._stream_changed = False
        self._live_stream = False
        self._tags: dict[str, list[Any]] = {}
        self._bad_uris: set[str] = set()

    @override
    def set_uri(
        self, uri: str, live_stream: bool = False, download: bool = False
    ) -> None:
        assert self._uri is None, "prepare change not called before set"
        self._position = DurationMs(0)
        self._uri = uri
        self._stream_changed = True
        self._live_stream = live_stream
        self._tags = {}

    @override
    def set_source_setup_callback(
        self, callback: Callable[[Gst.Element], None]
    ) -> None:
        self._source_setup_callback = callback

    @override
    def set_about_to_finish_callback(self, callback: Callable[[], None]) -> None:
        self._about_to_finish_callback = callback

    @override
    def get_position(self) -> DurationMs:
        return self._position

    @override
    def set_position(self, position: DurationMs) -> bool:
        self._position = position
        AudioListener.send("position_changed", position=position)
        return True

    @override
    def start_playback(self) -> bool:
        return self._change_state(PlaybackState.PLAYING)

    @override
    def pause_playback(self) -> bool:
        return self._change_state(PlaybackState.PAUSED)

    @override
    def prepare_change(self) -> bool:
        self._uri = None
        self._source_setup_callback = None
        return True

    @override
    def stop_playback(self) -> bool:
        return self._change_state(PlaybackState.STOPPED)

    @override
    def get_current_tags(self) -> dict[str, list[Any]]:
        return self._tags

    def _change_state(self, new_state: PlaybackState) -> bool:
        if not self._uri:
            return False

        if new_state == PlaybackState.STOPPED and self._uri:
            self._stream_changed = True
            self._uri = None

        if self._stream_changed:
            self._stream_changed = False
            AudioListener.send("stream_changed", uri=self._uri)

        if self._uri is not None:
            AudioListener.send("position_changed", position=0)

        old_state, self.state = self.state, new_state
        AudioListener.send(
            "state_changed",
            old_state=old_state,
            new_state=new_state,
            target_state=None,
        )

        if new_state == PlaybackState.PLAYING:
            self._tags["audio-codec"] = ["fake info..."]
            AudioListener.send("tags_changed", tags=["audio-codec"])

        return self._uri not in self._bad_uris

    def get_uri(self) -> str | None:
        return self._uri

    def trigger_fake_playback_failure(self, uri: str) -> None:
        self._bad_uris.add(uri)

    def trigger_fake_tags_changed(self, tags: dict[str, list[Any]]) -> None:
        self._tags.update(tags)
        AudioListener.send("tags_changed", tags=self._tags.keys())

    def get_source_setup_callback(self) -> Callable[[], None]:
        # This needs to be called from outside the actor or we lock up.
        def wrapper() -> None:
            if self._source_setup_callback:
                self._source_setup_callback(cast("Gst.Element", None))

        return wrapper

    def get_about_to_finish_callback(self) -> Callable[[], None]:
        # This needs to be called from outside the actor or we lock up.
        def wrapper() -> None:
            if self._about_to_finish_callback:
                self.prepare_change()
                self._about_to_finish_callback()

            if not self._uri or not self._about_to_finish_callback:
                self._tags = {}
                AudioListener.send("reached_end_of_stream")
            else:
                AudioListener.send("position_changed", position=0)
                AudioListener.send("stream_changed", uri=self._uri)

        return wrapper
