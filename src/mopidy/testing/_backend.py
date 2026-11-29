from __future__ import annotations

import logging
from typing import TYPE_CHECKING, ClassVar, override

import pykka
from pykka.typing import proxy_method

from mopidy import backend
from mopidy.models import Ref, SearchResult
from mopidy.types import Uri, UriScheme

if TYPE_CHECKING:
    from collections.abc import Iterable

    from mopidy.config import Config
    from mopidy.models import Image, Track
    from mopidy.types import DistinctField, Query, QueryValue, SearchField

    type _QueryKey = tuple[tuple[SearchField, tuple[QueryValue, ...]], ...]
    type _SearchKey = tuple[_QueryKey, tuple[Uri, ...] | None, bool]
    type _DistinctKey = tuple[str, _QueryKey | None]

logger = logging.getLogger(__name__)


class DummyBackend(pykka.ThreadingActor, backend.Backend):
    """A backend that gives the data that a test adds.

    It uses the URI scheme `dummy`. To use another URI scheme, make a subclass.

    The root directory for browsing has the URI `<scheme>:/`.

    If a test does not give the browse result, search result or distinct
    values for an input, the backend gives an empty result and logs a warning
    that shows the input. A URI with no images gives no images and no warning,
    because many tracks have no images.
    """

    uri_schemes: ClassVar[list[UriScheme]] = [UriScheme("dummy")]

    def __init__(self, config: Config) -> None:
        super().__init__(config=config)
        scheme = self.uri_schemes[0]
        self._library = _DummyLibraryProvider(
            backend=self,
            root_directory=Ref.directory(uri=Uri(f"{scheme}:/"), name=scheme),
        )
        self.library = self._library
        self.playback = backend.PlaybackProvider(backend=self)

    def add_tracks(self, *tracks: Track) -> None:
        """Add tracks that core can look up.

        A track with the same URI as an earlier track replaces it.
        """
        for track in tracks:
            self._library.tracks[track.uri] = track

    def set_images(self, *, uri: Uri, images: Iterable[Image]) -> None:
        """Set the images for `uri`."""
        self._library.images[uri] = list(images)

    def set_browse_result(self, *, uri: Uri, refs: Iterable[Ref]) -> None:
        """Set the result of a browse of `uri`."""
        self._library.browse_results[uri] = list(refs)

    def set_search_result(
        self,
        *,
        query: Query[SearchField],
        uris: Iterable[Uri] | None = None,
        exact: bool = False,
        result: SearchResult,
    ) -> None:
        """Set the result of a search.

        The result is only for this combination of `query`, `uris` and
        `exact`. The order of the values in `query` and of the URIs in `uris`
        must be the same as in the search. An empty `uris` is the same as
        `None`.
        """
        self._library.search_results[_search_key(query, uris, exact)] = result

    def set_distinct_result(
        self,
        *,
        field: DistinctField,
        query: Query[SearchField] | None = None,
        values: Iterable[str],
    ) -> None:
        """Set the distinct values of `field` for `query`."""
        self._library.distinct_results[_distinct_key(field, query)] = set(values)


class DummyBackendProxy(backend.BackendProxy):
    """[DummyBackend][mopidy.testing.DummyBackend] wrapped in a Pykka actor proxy."""

    add_tracks = proxy_method(DummyBackend.add_tracks)
    set_browse_result = proxy_method(DummyBackend.set_browse_result)
    set_images = proxy_method(DummyBackend.set_images)
    set_search_result = proxy_method(DummyBackend.set_search_result)
    set_distinct_result = proxy_method(DummyBackend.set_distinct_result)


class _DummyLibraryProvider(backend.LibraryProvider):
    def __init__(self, backend: backend.Backend, root_directory: Ref) -> None:
        super().__init__(backend)
        self.root_directory = root_directory
        self.tracks: dict[Uri, Track] = {}
        self.browse_results: dict[Uri, list[Ref]] = {}
        self.images: dict[Uri, list[Image]] = {}
        self.search_results: dict[_SearchKey, SearchResult] = {}
        self.distinct_results: dict[_DistinctKey, set[str]] = {}

    @override
    def browse(self, uri: Uri) -> list[Ref]:
        if uri not in self.browse_results:
            logger.warning("No browse result for uri=%r", uri)
            return []
        return self.browse_results[uri]

    @override
    def get_distinct(
        self,
        field: DistinctField,
        query: Query[SearchField] | None = None,
    ) -> set[str]:
        key = _distinct_key(field, query)
        if key not in self.distinct_results:
            logger.warning("No distinct result for field=%r, query=%r", field, query)
            return set()
        return self.distinct_results[key]

    @override
    def get_images(self, uris: Iterable[Uri]) -> dict[Uri, list[Image]]:
        return {uri: self.images.get(uri, []) for uri in uris}

    @override
    def lookup_many(self, uris: Iterable[Uri]) -> dict[Uri, list[Track]]:
        return {uri: [self.tracks[uri]] if uri in self.tracks else [] for uri in uris}

    @override
    def search(
        self,
        query: Query[SearchField],
        uris: Iterable[Uri] | None = None,
        exact: bool = False,
    ) -> SearchResult:
        key = _search_key(query, uris, exact)
        if key not in self.search_results:
            logger.warning(
                "No search result for query=%r, uris=%r, exact=%r", query, uris, exact
            )
            return SearchResult()
        return self.search_results[key]


def _search_key(
    query: Query[SearchField],
    uris: Iterable[Uri] | None,
    exact: bool,
) -> _SearchKey:
    # Core gives None to the backend in place of an empty list of URIs.
    return (_query_key(query), tuple(uris) if uris else None, exact)


def _distinct_key(
    field: DistinctField,
    query: Query[SearchField] | None,
) -> _DistinctKey:
    # Core gives the field `track_name` to the backend as `track`, until
    # mopidy/mopidy#2375.
    return (
        "track_name" if field == "track" else field,
        _query_key(query) if query is not None else None,
    )


def _query_key(query: Query[SearchField]) -> _QueryKey:
    # Core changes a string value to a list with one item.
    return tuple(
        sorted(
            (field, (values,) if isinstance(values, str) else tuple(values))
            for field, values in query.items()
        )
    )
