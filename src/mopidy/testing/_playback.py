from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

    import pykka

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
        wait_for_core: Callable[[], None],
    ) -> None:
        self._audio = audio

        # Each trigger calls this first. A test can call core with no
        # `.get()`, for example `core.playback.play()`, and then call a
        # trigger at once. The call can still be in the inbox of core. The
        # triggers act on the dummy audio actor, not through core. Without
        # this wait, a trigger acts on the old state, for example it sets a
        # stream title before play() starts the stream, and play() then
        # clears the title. The result depends on thread timing, so the test
        # fails only sometimes.
        self._wait_for_earlier_calls_to_core = wait_for_core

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
