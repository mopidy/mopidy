import pydantic
import pytest

from mopidy.models import Album, Artist
from mopidy.types import Uri
from tests.factories import AlbumFactory, ArtistFactory


def test_uri() -> None:
    uri = "an_uri"
    album = AlbumFactory.build(uri=uri)
    assert album.uri == uri
    with pytest.raises(pydantic.ValidationError):
        album.uri = None  # ty: ignore[invalid-assignment]


def test_name() -> None:
    name = "a name"
    album = AlbumFactory.build(name=name)
    assert album.name == name
    with pytest.raises(pydantic.ValidationError):
        album.name = None  # ty: ignore[invalid-assignment]


def test_artists() -> None:
    artist = ArtistFactory.build()
    album = AlbumFactory.build(artists=[artist])
    assert artist in album.artists
    with pytest.raises(pydantic.ValidationError):
        album.artists = frozenset()  # ty: ignore[invalid-assignment]


def test_num_tracks() -> None:
    num_tracks = 11
    album = AlbumFactory.build(num_tracks=num_tracks)
    assert album.num_tracks == num_tracks
    with pytest.raises(pydantic.ValidationError):
        album.num_tracks = None  # ty: ignore[invalid-assignment]


def test_num_discs() -> None:
    num_discs = 2
    album = AlbumFactory.build(num_discs=num_discs)
    assert album.num_discs == num_discs
    with pytest.raises(pydantic.ValidationError):
        album.num_discs = None  # ty: ignore[invalid-assignment]


@pytest.mark.parametrize("date", ["1977", "1977-01", "1977-01-01"])
def test_date(date: str) -> None:
    album = AlbumFactory.build(date=date)
    assert album.date == date
    with pytest.raises(pydantic.ValidationError):
        album.date = None  # ty: ignore[invalid-assignment]


@pytest.mark.parametrize(
    "date", ["77", "1977-1-1", "1977/01/01", "1977-01-01T00:00:00"]
)
def test_date_rejects_invalid(date: str) -> None:
    with pytest.raises(pydantic.ValidationError):
        AlbumFactory.build(date=date)


def test_musicbrainz_id() -> None:
    mb_id = "0383dadf-2a4e-4d10-a46a-e9e041da8eb3"
    album = AlbumFactory.build(musicbrainz_id=mb_id)
    assert album.musicbrainz_id == mb_id
    with pytest.raises(pydantic.ValidationError):
        album.musicbrainz_id = None  # ty: ignore[invalid-assignment]


def test_invalid_kwarg() -> None:
    with pytest.raises(pydantic.ValidationError):
        AlbumFactory.build(foo="baz")


def test_repr_without_artists() -> None:
    assert repr(
        Album(uri=Uri("uri"), name="name"),
    ) == (
        "Album(uri='uri', name='name', artists=frozenset(), num_tracks=None, "
        "num_discs=None, date=None, musicbrainz_id=None)"
    )


def test_repr_with_artists() -> None:
    assert repr(
        Album(
            uri=Uri("uri"),
            name="name",
            artists=frozenset({Artist(name="foo")}),
        )
    ) == (
        "Album(uri='uri', name='name', artists=frozenset({Artist(uri=None, "
        "name='foo', sortname=None, musicbrainz_id=None)}), num_tracks=None, "
        "num_discs=None, date=None, musicbrainz_id=None)"
    )


def test_serialize_without_artists() -> None:
    assert Album(
        uri=Uri("uri"),
        name="name",
    ).serialize() == {
        "__model__": "Album",
        "uri": "uri",
        "name": "name",
        "artists": [],
    }


def test_serialize_with_artists() -> None:
    artist = Artist(name="foo")
    assert Album(
        uri=Uri("uri"),
        name="name",
        artists=frozenset({artist}),
    ).serialize() == {
        "__model__": "Album",
        "uri": "uri",
        "name": "name",
        "artists": [artist.serialize()],
    }
