import pydantic
import pytest

from mopidy.models import SearchResult
from mopidy.types import Uri
from tests.factories import (
    AlbumFactory,
    ArtistFactory,
    SearchResultFactory,
    TrackFactory,
)


def test_uri() -> None:
    uri = "an_uri"
    result = SearchResultFactory.build(uri=uri)
    assert result.uri == uri
    with pytest.raises(pydantic.ValidationError):
        result.uri = None  # ty: ignore[invalid-assignment]


def test_tracks() -> None:
    tracks = TrackFactory.batch(3)
    result = SearchResultFactory.build(tracks=tracks)
    assert list(result.tracks) == tracks
    with pytest.raises(pydantic.ValidationError):
        result.tracks = ()  # ty: ignore[invalid-assignment]


def test_artists() -> None:
    artists = ArtistFactory.batch(3)
    result = SearchResultFactory.build(artists=artists)
    assert list(result.artists) == artists
    with pytest.raises(pydantic.ValidationError):
        result.artists = ()  # ty: ignore[invalid-assignment]


def test_albums() -> None:
    albums = AlbumFactory.batch(3)
    result = SearchResultFactory.build(albums=albums)
    assert list(result.albums) == albums
    with pytest.raises(pydantic.ValidationError):
        result.albums = ()  # ty: ignore[invalid-assignment]


def test_repr_without_results() -> None:
    assert (
        repr(SearchResult(uri=Uri("uri")))
        == "SearchResult(uri='uri', tracks=(), artists=(), albums=())"
    )


def test_serialize_without_results() -> None:
    assert SearchResult(uri=Uri("uri")).serialize() == {
        "__model__": "SearchResult",
        "uri": "uri",
        "albums": [],
        "artists": [],
        "tracks": [],
    }
