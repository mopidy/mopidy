from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar, override

import pykka
from pykka.typing import proxy_method

from mopidy import backend
from mopidy.types import UriScheme

if TYPE_CHECKING:
    from collections.abc import Iterable

    from mopidy.config import Config
    from mopidy.models import Track
    from mopidy.types import Uri


class DummyBackend(pykka.ThreadingActor, backend.Backend):
    """A backend that gives the tracks that a test adds.

    It uses the URI scheme `dummy`. To use another URI scheme, make a subclass.
    """

    uri_schemes: ClassVar[list[UriScheme]] = [UriScheme("dummy")]

    def __init__(self, config: Config) -> None:
        super().__init__(config=config)
        self._library = _DummyLibraryProvider(backend=self)
        self.library = self._library
        self.playback = backend.PlaybackProvider(backend=self)

    def add_tracks(self, *tracks: Track) -> None:
        """Add tracks that core can look up.

        A track with the same URI as an earlier track replaces it.
        """
        for track in tracks:
            self._library.tracks[track.uri] = track


class DummyBackendProxy(backend.BackendProxy):
    """[DummyBackend][mopidy.testing.DummyBackend] wrapped in a Pykka actor proxy."""

    add_tracks = proxy_method(DummyBackend.add_tracks)


class _DummyLibraryProvider(backend.LibraryProvider):
    def __init__(self, backend: backend.Backend) -> None:
        super().__init__(backend)
        self.tracks: dict[Uri, Track] = {}

    @override
    def lookup_many(self, uris: Iterable[Uri]) -> dict[Uri, list[Track]]:
        return {uri: [self.tracks[uri]] if uri in self.tracks else [] for uri in uris}
