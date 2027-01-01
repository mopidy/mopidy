"""A dummy backend for use in tests.

This backend implements the backend API in the simplest way possible. Only
`test_playback.py` uses it. Other tests use `mopidy.testing`.
"""

from collections.abc import Iterable
from typing import ClassVar

import pykka

from mopidy import backend
from mopidy.audio import AudioProxy
from mopidy.backend import Backend
from mopidy.config import Config
from mopidy.models import Playlist, Ref, SearchResult, Track
from mopidy.types import DistinctField, DurationMs, Query, SearchField, Uri, UriScheme


def create_proxy(
    config: Config | None = None, audio: AudioProxy | None = None
) -> "pykka.ActorProxy[DummyBackend]":
    return DummyBackend.start(config=config, audio=audio).proxy()


class DummyBackend(pykka.ThreadingActor, backend.Backend):
    uri_schemes: ClassVar[list[UriScheme]] = [UriScheme("dummy")]

    def __init__(self, config: Config, audio: AudioProxy | None) -> None:
        super().__init__()

        self.library = DummyLibraryProvider(backend=self)
        if audio:
            self.playback = backend.PlaybackProvider(audio=audio, backend=self)
        else:
            self.playback = DummyPlaybackProvider(backend=self)
        self.playlists = DummyPlaylistsProvider(backend=self)


class DummyLibraryProvider(backend.LibraryProvider):
    root_directory = Ref.directory(uri=Uri("dummy:/"), name="dummy")

    def __init__(self, backend: Backend) -> None:
        super().__init__(backend)
        self.dummy_library: list[Track] = []
        self.dummy_get_distinct_result: dict[DistinctField, set[str]] = {}
        self.dummy_browse_result: dict[Uri, list[Ref]] = {}
        self.dummy_find_exact_result = SearchResult()
        self.dummy_search_result = SearchResult()

    def browse(self, uri: Uri) -> list[Ref]:
        return self.dummy_browse_result.get(uri, [])

    def get_distinct(
        self, field: DistinctField, query: Query[SearchField] | None = None
    ) -> set[str]:
        return self.dummy_get_distinct_result.get(field, set())

    def lookup_many(self, uris: Iterable[Uri]) -> dict[Uri, list[Track]]:
        return {uri: [t for t in self.dummy_library if uri == t.uri] for uri in uris}

    def refresh(self, uri: Uri | None = None) -> None:
        pass

    def search(
        self,
        query: Query[SearchField] | None = None,
        uris: Iterable[Uri] | None = None,
        exact: bool = False,
    ) -> SearchResult:
        if exact:  # TODO: remove uses of dummy_find_exact_result
            return self.dummy_find_exact_result
        return self.dummy_search_result


class DummyPlaybackProvider(backend.PlaybackProvider):
    def __init__(self, *, backend: Backend) -> None:
        super().__init__(backend=backend)
        self._uri: Uri | None = None
        self._time_position = DurationMs(0)

    def pause(self) -> bool:
        return True

    def play(self) -> bool:
        return self._uri is not None and self._uri != "dummy:error"

    def change_track(self, track: Track) -> bool:
        """Pass a track with URI 'dummy:error' to force failure"""
        self._uri = track.uri
        self._time_position = DurationMs(0)
        return True

    def prepare_change(self) -> None:
        pass

    def resume(self) -> bool:
        return True

    def seek(self, time_position: DurationMs) -> bool:
        self._time_position = time_position
        return True

    def stop(self) -> bool:
        self._uri = None
        return True

    def get_time_position(self) -> DurationMs:
        return self._time_position


class DummyPlaylistsProvider(backend.PlaylistsProvider):
    def __init__(self, backend: Backend) -> None:
        super().__init__(backend)
        self._playlists: list[Playlist] = []
        self._allow_save = True

    def set_dummy_playlists(self, playlists: list[Playlist]) -> None:
        """For tests using the dummy provider through an actor proxy."""
        self._playlists = playlists

    def set_allow_save(self, enabled: bool) -> None:
        self._allow_save = enabled

    def as_list(self) -> list[Ref]:
        return [Ref.playlist(uri=pl.uri, name=pl.name) for pl in self._playlists]

    def get_items(self, uri: Uri) -> list[Ref] | None:
        playlist = self.lookup(uri)
        if playlist is None:
            return None
        return [Ref.track(uri=t.uri, name=t.name) for t in playlist.tracks]

    def lookup(self, uri: Uri) -> Playlist | None:
        for playlist in self._playlists:
            if playlist.uri == uri:
                return playlist
        return None

    def refresh(self) -> None:
        pass

    def create(self, name: str) -> Playlist:
        playlist = Playlist(name=name, uri=Uri(f"dummy:{name}"))
        self._playlists.append(playlist)
        return playlist

    def delete(self, uri: Uri) -> bool:
        playlist = self.lookup(uri)
        if playlist is None:
            return False
        self._playlists.remove(playlist)
        return True

    def save(self, playlist: Playlist) -> Playlist | None:
        if not self._allow_save:
            return None

        old_playlist = self.lookup(playlist.uri)

        if old_playlist is not None:
            index = self._playlists.index(old_playlist)
            self._playlists[index] = playlist
        else:
            self._playlists.append(playlist)

        return playlist
