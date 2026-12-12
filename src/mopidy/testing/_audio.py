from __future__ import annotations

from typing import TYPE_CHECKING, Any, override

import pykka

from mopidy.audio._api import Audio
from mopidy.audio._listener import AudioListener
from mopidy.types import DurationMs, PlaybackState

if TYPE_CHECKING:
    from collections.abc import Callable

    from mopidy._lib.gi import Gst


class DummyAudio(pykka.ThreadingActor, Audio):
    """An audio actor with no media framework.

    It sends the audio events that core needs for each play.
    """

    def __init__(self) -> None:
        super().__init__()
        self.state = PlaybackState.STOPPED
        self._position = DurationMs(0)
        self._uri: str | None = None
        # True if the next state change sends `stream_changed`, because
        # the stream for the URI has not started.
        self._stream_pending = False
        self._tags: dict[str, list[Any]] = {}
        self._about_to_finish_callback: Callable[[], None] | None = None
        self._failing_uris: set[str] = set()

    @override
    def set_uri(
        self,
        uri: str,
        live_stream: bool = False,
        download: bool = False,
    ) -> None:
        self._position = DurationMs(0)
        self._uri = uri
        self._stream_pending = True
        self._tags = {}

    @override
    def set_source_setup_callback(
        self,
        callback: Callable[[Gst.Element], None],
    ) -> None:
        pass

    @override
    def set_about_to_finish_callback(
        self,
        callback: Callable[[], None] | None,
    ) -> None:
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
        return True

    @override
    def stop_playback(self) -> bool:
        return self._change_state(PlaybackState.STOPPED)

    @override
    def get_current_tags(self) -> dict[str, list[Any]]:
        return self._tags

    def fail_uri(self, uri: str) -> None:
        """Make each later start of a stream with this URI fail."""
        self._failing_uris.add(uri)

    def set_stream_title(self, title: str | None) -> None:
        """Set the title tag of the current stream, and send the tag event."""
        # Core ignores a tag event if the tags are empty. An empty list
        # clears the stream title in core.
        self._tags["title"] = [] if title is None else [title]
        AudioListener.send("tags_changed", tags={"title"})

    def begin_end_of_stream(self) -> Callable[[], None] | None:
        """Prepare a URI change, and give the about-to-finish callback.

        The caller must call the callback outside of this actor, because the
        callback calls this actor through core and the backend.
        """
        self.prepare_change()
        return self._about_to_finish_callback

    def finish_end_of_stream(self) -> None:
        """Send the events for the end of the current stream.

        If the about-to-finish callback set a new URI, the next stream starts.
        If it set no URI, or the next stream fails, playback reaches the end
        of the stream.
        """
        if self._uri is None or self._next_stream_fails():
            self._uri = None
            self._tags = {}
            AudioListener.send("reached_end_of_stream")
        else:
            self._position = DurationMs(0)
            self._stream_pending = False
            AudioListener.send("position_changed", position=0)
            AudioListener.send("stream_changed", uri=self._uri)

    def _change_state(self, new_state: PlaybackState) -> bool:
        if self._uri is None:
            return False

        if new_state != PlaybackState.STOPPED and self._next_stream_fails():
            return False

        if new_state == PlaybackState.STOPPED:
            self._stream_pending = True
            self._uri = None

        if self._stream_pending:
            self._stream_pending = False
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
        return True

    def _next_stream_fails(self) -> bool:
        """Tell if the stream for the URI fails when it starts."""
        return self._stream_pending and self._uri in self._failing_uris
