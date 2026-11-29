# ruff: noqa: ARG002

from __future__ import annotations

import logging
import warnings
from contextvars import ContextVar
from typing import TYPE_CHECKING, Any, overload

import pykka
from pykka.typing import proxy_method

if TYPE_CHECKING:
    from mopidy._lib.gi import Gst
    from mopidy.audio._api import AudioProxy
    from mopidy.models import Track
    from mopidy.types import DurationMs, Uri

    from ._backend import Backend


logger = logging.getLogger(__name__)

# The audio actor for the playback providers that a backend creates in its
# `__init__()`. The backend start function sets it around each backend start.
_audio_context: ContextVar[AudioProxy | None] = ContextVar(
    "mopidy_backend_audio",
    default=None,
)

_NO_BACKEND: Any = object()


@pykka.traversable
class PlaybackProvider:
    """A playback provider provides audio playback control.

    /// warning | Deprecated `audio` argument
    The `audio` argument is deprecated since Mopidy 4.1, and will be removed in
    Mopidy 5.0. Create the provider with only `backend`.
    ///

    Args:
        audio: Deprecated.
        backend: The backend that owns this provider.
    """

    @overload
    def __init__(self, audio: AudioProxy, backend: Backend) -> None: ...

    @overload
    def __init__(self, *, backend: Backend) -> None: ...

    def __init__(
        self,
        audio: AudioProxy | None = None,
        backend: Backend = _NO_BACKEND,
    ) -> None:
        if backend is _NO_BACKEND:
            msg = "PlaybackProvider() missing required argument: 'backend'"
            raise TypeError(msg)
        if audio is not None:
            warnings.warn(
                "The audio argument of PlaybackProvider is deprecated since "
                "Mopidy 4.1, and will be removed in Mopidy 5.0. Give only the "
                "backend argument.",
                DeprecationWarning,
                stacklevel=2,
            )
        self._audio = audio if audio is not None else _audio_context.get()
        self.backend = backend

    def _get_audio(self) -> AudioProxy:
        if self._audio is None:
            msg = (
                "No audio actor is available to the playback provider. "
                "Tests that drive playback must use mopidy.testing.DummyServer."
            )
            raise RuntimeError(msg)
        return self._audio

    def pause(self) -> bool:
        """Pause playback.

        *MAY be reimplemented by subclass.*

        Returns `True` if successful, else `False`.
        """
        return self._get_audio().pause_playback().get()

    def play(self) -> bool:
        """Start playback.

        *MAY be reimplemented by subclass.*

        Returns `True` if successful, else `False`.
        """
        return self._get_audio().start_playback().get()

    def prepare_change(self) -> None:
        """Indicate that an URI change is about to happen.

        *MAY be reimplemented by subclass.*

        It is extremely unlikely it makes sense for any backends to override
        this. For most practical purposes it should be considered an internal
        call between backends and core that backend authors should not touch.
        """
        self._get_audio().prepare_change().get()

    def translate_uri(self, uri: Uri) -> Uri | None:
        """Convert custom URI scheme to real playable URI.

        *MAY be reimplemented by subclass.*

        This is very likely the *only* thing you need to override as a backend
        author. Typically this is where you convert any Mopidy-specific URI to
        a real URI and then return it. If you can't convert the URI just return
        `None`.

        Args:
            uri: The URI to translate.
        """
        return uri

    def is_live(self, uri: Uri) -> bool:
        """Decide if the URI should be treated as a live stream or not.

        *MAY be reimplemented by subclass.*

        Playing a source as a live stream disables buffering, which reduces
        latency before playback starts, and discards data when paused.
        """
        return False

    def should_download(self, uri: Uri) -> bool:
        """Attempt progressive download buffering for the URI or not.

        *MAY be reimplemented by subclass.*

        When streaming a fixed length file, the entire file can be buffered
        to improve playback performance.
        """
        return False

    def on_source_setup(self, source: Gst.Element) -> None:
        """Called when a new GStreamer source is created, to allow configuration.

        This runs in the audio thread so should not block.

        *MAY be reimplemented by subclass.*

        Args:
            source: The GStreamer source element.
        """

    def change_track(self, track: Track) -> bool:
        """Switch to provided track.

        *MAY be reimplemented by subclass.*

        It is unlikely it makes sense for any backends to override this. For
        most practical purposes it should be considered an internal call between
        backends and core that backend authors should not touch.

        The default implementation will call [translate_uri][], which is what
        you want to implement.

        Args:
            track: The track to play.
        """
        uri = self.translate_uri(track.uri)
        if uri != track.uri:
            logger.debug("Backend translated URI from %s to %s", track.uri, uri)
        if uri is None:
            return False
        audio = self._get_audio()
        audio.set_source_setup_callback(self.on_source_setup).get()
        audio.set_uri(
            uri,
            live_stream=self.is_live(uri),
            download=self.should_download(uri),
        ).get()
        return True

    def resume(self) -> bool:
        """Resume playback at the same time position playback was paused.

        *MAY be reimplemented by subclass.*

        Returns `True` if successful, else `False`.
        """
        return self._get_audio().start_playback().get()

    def seek(self, time_position: DurationMs) -> bool:
        """Seek to a given time position.

        *MAY be reimplemented by subclass.*

        Returns `True` if successful, else `False`.
        """
        return self._get_audio().set_position(time_position).get()

    def stop(self) -> bool:
        """Stop playback.

        *MAY be reimplemented by subclass.*

        Should not be used for tracking if tracks have been played or when we
        are done playing them.

        Returns `True` if successful, else `False`.
        """
        return self._get_audio().stop_playback().get()

    def get_time_position(self) -> DurationMs:
        """Get the current time position in milliseconds.

        *MAY be reimplemented by subclass.*
        """
        return self._get_audio().get_position().get()


class PlaybackProviderProxy:
    pause = proxy_method(PlaybackProvider.pause)
    play = proxy_method(PlaybackProvider.play)
    prepare_change = proxy_method(PlaybackProvider.prepare_change)
    translate_uri = proxy_method(PlaybackProvider.translate_uri)
    is_live = proxy_method(PlaybackProvider.is_live)
    should_download = proxy_method(PlaybackProvider.should_download)
    on_source_setup = proxy_method(PlaybackProvider.on_source_setup)
    change_track = proxy_method(PlaybackProvider.change_track)
    resume = proxy_method(PlaybackProvider.resume)
    seek = proxy_method(PlaybackProvider.seek)
    stop = proxy_method(PlaybackProvider.stop)
    get_time_position = proxy_method(PlaybackProvider.get_time_position)
