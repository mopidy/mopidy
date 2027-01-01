import pydantic
import pytest

from mopidy.models import Album, Artist, Track
from mopidy.types import Uri
from tests.factories import AlbumFactory, ArtistFactory, TrackFactory


def test_uri() -> None:
    uri = "an_uri"
    track = TrackFactory.build(uri=uri)
    assert track.uri == uri
    with pytest.raises(pydantic.ValidationError):
        track.uri = Uri("")  # ty: ignore[invalid-assignment]


def test_name() -> None:
    name = "a name"
    track = TrackFactory.build(name=name)
    assert track.name == name
    with pytest.raises(pydantic.ValidationError):
        track.name = None  # ty: ignore[invalid-assignment]


def test_artists() -> None:
    artists = ArtistFactory.batch(2)
    track = TrackFactory.build(artists=artists)
    assert set(track.artists) == set(artists)
    with pytest.raises(pydantic.ValidationError):
        track.artists = frozenset()  # ty: ignore[invalid-assignment]


def test_composers() -> None:
    artists = ArtistFactory.batch(2)
    track = TrackFactory.build(composers=artists)
    assert set(track.composers) == set(artists)
    with pytest.raises(pydantic.ValidationError):
        track.composers = frozenset()  # ty: ignore[invalid-assignment]


def test_performers() -> None:
    artists = ArtistFactory.batch(2)
    track = TrackFactory.build(performers=artists)
    assert set(track.performers) == set(artists)
    with pytest.raises(pydantic.ValidationError):
        track.performers = frozenset()  # ty: ignore[invalid-assignment]


def test_album() -> None:
    album = AlbumFactory.build()
    track = TrackFactory.build(album=album)
    assert track.album == album
    with pytest.raises(pydantic.ValidationError):
        track.album = AlbumFactory.build()  # ty: ignore[invalid-assignment]


def test_track_no() -> None:
    track_no = 7
    track = TrackFactory.build(track_no=track_no)
    assert track.track_no == track_no
    with pytest.raises(pydantic.ValidationError):
        track.track_no = None  # ty: ignore[invalid-assignment]


def test_disc_no() -> None:
    disc_no = 2
    track = TrackFactory.build(disc_no=disc_no)
    assert track.disc_no == disc_no
    with pytest.raises(pydantic.ValidationError):
        track.disc_no = None  # ty: ignore[invalid-assignment]


@pytest.mark.parametrize("date", ["1977", "1977-01", "1977-01-01"])
def test_date(date: str) -> None:
    track = TrackFactory.build(date=date)
    assert track.date == date
    with pytest.raises(pydantic.ValidationError):
        track.date = None  # ty: ignore[invalid-assignment]


@pytest.mark.parametrize(
    "date", ["77", "1977-1-1", "1977/01/01", "1977-01-01T00:00:00"]
)
def test_date_rejects_invalid(date: str) -> None:
    with pytest.raises(pydantic.ValidationError):
        TrackFactory.build(date=date)


def test_length() -> None:
    length = 137000
    track = TrackFactory.build(length=length)
    assert track.length == length
    with pytest.raises(pydantic.ValidationError):
        track.length = None  # ty: ignore[invalid-assignment]


def test_bitrate() -> None:
    bitrate = 160
    track = TrackFactory.build(bitrate=bitrate)
    assert track.bitrate == bitrate
    with pytest.raises(pydantic.ValidationError):
        track.bitrate = None  # ty: ignore[invalid-assignment]


def test_musicbrainz_id() -> None:
    mb_id = "0383dadf-2a4e-4d10-a46a-e9e041da8eb3"
    track = TrackFactory.build(musicbrainz_id=mb_id)
    assert track.musicbrainz_id == mb_id
    with pytest.raises(pydantic.ValidationError):
        track.musicbrainz_id = None  # ty: ignore[invalid-assignment]


def test_repr_without_artists() -> None:
    assert repr(
        Track(
            uri=Uri("uri"),
            name="name",
        )
    ) == (
        "Track(uri='uri', name='name', artists=frozenset(), album=None, "
        "composers=frozenset(), performers=frozenset(), genre=None, track_no=None, "
        "disc_no=None, date=None, length=None, bitrate=None, comment=None, "
        "musicbrainz_id=None, last_modified=None)"
    )


def test_repr_with_artists() -> None:
    assert repr(
        Track(
            uri=Uri("uri"),
            name="name",
            artists=frozenset({Artist(name="foo")}),
        )
    ) == (
        "Track(uri='uri', name='name', artists=frozenset({Artist(uri=None, name='foo', "
        "sortname=None, musicbrainz_id=None)}), album=None, composers=frozenset(), "
        "performers=frozenset(), genre=None, track_no=None, disc_no=None, date=None, "
        "length=None, bitrate=None, comment=None, musicbrainz_id=None, "
        "last_modified=None)"
    )


def test_serialize_without_artists() -> None:
    assert Track(
        uri=Uri("uri"),
        name="name",
    ).serialize() == {
        "__model__": "Track",
        "uri": "uri",
        "name": "name",
        "artists": [],
        "composers": [],
        "performers": [],
    }


def test_serialize_with_artists() -> None:
    artist = Artist(name="foo")
    assert Track(
        uri=Uri("uri"),
        name="name",
        artists=frozenset({artist}),
    ).serialize() == {
        "__model__": "Track",
        "uri": "uri",
        "name": "name",
        "artists": [artist.serialize()],
        "composers": [],
        "performers": [],
    }


def test_serialize_with_album() -> None:
    album = Album(name="foo")
    assert Track(
        uri=Uri("uri"),
        name="name",
        album=album,
    ).serialize() == {
        "__model__": "Track",
        "uri": "uri",
        "name": "name",
        "artists": [],
        "album": album.serialize(),
        "composers": [],
        "performers": [],
    }
