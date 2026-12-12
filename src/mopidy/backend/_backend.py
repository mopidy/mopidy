from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

import pykka
from pykka.typing import ActorMemberMixin, proxy_field, proxy_method

if TYPE_CHECKING:
    from mopidy.audio._api import AudioProxy
    from mopidy.config import Config
    from mopidy.types import UriScheme

    from ._library import LibraryProvider, LibraryProviderProxy
    from ._playback import PlaybackProvider, PlaybackProviderProxy
    from ._playlists import PlaylistsProvider, PlaylistsProviderProxy


class Backend:
    """Backend API.

    If the backend has problems during initialization it should raise
    [BackendError][mopidy.exceptions.BackendError] with a descriptive error
    message. This will make Mopidy print the error message and exit so that
    the user can fix the issue.

    /// warning | Deprecated `audio` argument
    The `audio` argument is deprecated since Mopidy 4.1, and will be removed in
    Mopidy 5.0. Leave out `audio` from the backend's `__init__()`, and create
    the playback provider as `PlaybackProvider(backend=self)`.
    ///

    Args:
        config: The global config object.
        audio: Deprecated.
    """

    library: LibraryProvider | None = None
    """The library provider.

    An instance of [LibraryProvider][], or `None` if the backend doesn't
    provide a library.
    """

    playback: PlaybackProvider | None = None
    """The playback provider.

    An instance of [PlaybackProvider][], or `None` if the backend doesn't
    provide playback.
    """

    playlists: PlaylistsProvider | None = None
    """The playlists provider.

    An instance of [PlaylistsProvider][], or `None` if the backend doesn't
    provide playlists.
    """

    uri_schemes: ClassVar[list[UriScheme]] = []
    """List of URI schemes this backend can handle."""

    def __init__(
        self,
        *,
        config: Config,  # noqa: ARG002
        audio: AudioProxy | None = None,  # noqa: ARG002
    ) -> None:
        super().__init__()

    # Because the providers is marked as pykka.traversable(), we can't get()
    # them from another actor, and need helper methods to check if the
    # providers are set or None.

    def has_library(self) -> bool:
        return self.library is not None

    def has_library_browse(self) -> bool:
        return self.library is not None and self.library.root_directory is not None

    def has_playback(self) -> bool:
        return self.playback is not None

    def has_playlists(self) -> bool:
        return self.playlists is not None

    def ping(self) -> bool:
        """Called to check if the actor is still alive."""
        return True


class BackendActor(pykka.ThreadingActor, Backend):
    pass


class BackendProxy(ActorMemberMixin, pykka.ActorProxy[BackendActor]):
    """Backend wrapped in a Pykka actor proxy."""

    library: LibraryProviderProxy
    playback: PlaybackProviderProxy
    playlists: PlaylistsProviderProxy
    uri_schemes = proxy_field(BackendActor.uri_schemes)
    has_library = proxy_method(BackendActor.has_library)
    has_library_browse = proxy_method(BackendActor.has_library_browse)
    has_playback = proxy_method(BackendActor.has_playback)
    has_playlists = proxy_method(BackendActor.has_playlists)
    ping = proxy_method(BackendActor.ping)
