from __future__ import annotations

import urllib.parse
from typing import TYPE_CHECKING

from mopidy.types import UriScheme

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    import pykka

    from mopidy.backend import BackendProxy
    from mopidy.types import Uri

    from ._audio import DummyAudio


class DummyPlayback:
    """Playback triggers: methods that make playback events happen.

    Use the instance at [DummyServer.playback][mopidy.testing.DummyServer.playback].

    A playback trigger first waits for core to handle each message that is in
    its inbox at the call. Thus a trigger acts after earlier calls to core,
    also calls that did not wait for the answer.

    When a playback trigger returns, each message that it causes to core is in
    the inbox of core, so a later call to core gets the result. To read the
    result from something that is not core, first call
    [DummyServer.wait_for_core][mopidy.testing.DummyServer.wait_for_core].
    """

    def __init__(
        self,
        audio: pykka.ActorProxy[DummyAudio],
        *,
        backends: Mapping[UriScheme, BackendProxy],
        wait_for_core: Callable[[], None],
    ) -> None:
        self._audio = audio
        self._backends = backends

        # Each trigger calls this first. A test can call core with no
        # `.get()`, for example `core.playback.play()`, and then call a
        # trigger at once. The call can still be in the inbox of core. The
        # triggers act on the dummy audio actor, not through core. Without
        # this wait, a trigger acts on the old state, for example it sets a
        # stream title before play() starts the stream, and play() then
        # clears the title. The result depends on thread timing, so the test
        # fails only sometimes.
        self._wait_for_earlier_calls_to_core = wait_for_core

    def fail_track(self, *, uri: Uri) -> None:
        """Make each later play of a track give a stream error.

        When core plays the track, core continues as for a real stream error:
        it marks the track as unplayable, and tries the next track. When the
        current stream ends and the next track is this track, playback stops.

        The stream that plays when you call this method continues to play.

        This method does not support a backend that gives a different
        playback target each time the track plays.

        Args:
            uri: The track URI.

        Raises:
            ValueError: If no backend with playback has the URI scheme.
        """
        self._wait_for_earlier_calls_to_core()
        scheme = UriScheme(urllib.parse.urlparse(uri).scheme)
        backend = self._backends.get(scheme)
        if backend is None:
            msg = (
                f"No backend with playback has the URI scheme of {uri!r}. "
                f"The URI schemes are {sorted(self._backends)!r}."
            )
            raise ValueError(msg)
        target = backend.playback.translate_uri(uri).get()
        if target is None:
            # Core handles a track with no playback target as unplayable.
            return
        self._audio.fail_uri(target).get()

    def end_stream(self) -> None:
        """Make the current stream reach its end.

        Core continues with the next track, as at the end of a real stream.
        """
        self._wait_for_earlier_calls_to_core()
        callback = self._audio.begin_end_of_stream().get()
        if callback is not None:
            # Core changes the track through the backend, which calls the
            # audio actor. This must run outside of the audio actor.
            callback()
        self._audio.finish_end_of_stream().get()

    def set_stream_metadata(self, *, title: str | None = None) -> None:
        """Make the current stream report this stream metadata.

        Args:
            title: The stream title. Core sends the
                [stream_title_changed][mopidy.core.CoreListener.stream_title_changed]
                event, as for a real stream. `None` clears the stream title.
        """
        self._wait_for_earlier_calls_to_core()
        self._audio.set_stream_title(title).get()
