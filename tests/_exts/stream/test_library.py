from typing import Any
from unittest import mock

import pytest
from pytest_httpx import HTTPXMock
from pytest_mock import MockerFixture

from mopidy._exts.stream import actor
from mopidy._lib import paths
from mopidy.backend import LibraryProvider
from mopidy.config import Config
from mopidy.media import MediaInfo, MediaReader, PlaybackTarget
from mopidy.models import Track
from mopidy.types import Uri
from tests import path_to_data_dir


@pytest.fixture
def config() -> dict[str, Any]:
    return {
        "proxy": {},
        "stream": {
            "timeout": 1000,
            "metadata_blacklist": [],
            "protocols": ["file"],
        },
        "file": {"enabled": False},
    }


@pytest.fixture
def track_uri() -> Uri:
    return paths.path_to_uri(path_to_data_dir("song1.wav"))


def make_library(config: dict[str, Any]) -> LibraryProvider:
    library = actor.StreamBackend(config=Config(config)).library
    assert library
    return library


def test_lookup_ignores_unknown_scheme(config: dict[str, Any]) -> None:
    library = make_library(config)
    assert library.lookup(Uri("http://example.com")) == []


def test_lookup_respects_blacklist(config: dict[str, Any], track_uri: Uri) -> None:
    config["stream"]["metadata_blacklist"].append(track_uri)
    library = make_library(config)

    assert library.lookup(track_uri) == [Track(uri=track_uri)]


def test_lookup_respects_blacklist_globbing(
    config: dict[str, Any], track_uri: Uri
) -> None:
    blacklist_glob = paths.path_to_uri(path_to_data_dir("")) + "*"
    config["stream"]["metadata_blacklist"].append(blacklist_glob)
    library = make_library(config)

    assert library.lookup(track_uri) == [Track(uri=track_uri)]


def test_lookup_converts_uri_metadata_to_track(
    config: dict[str, Any], track_uri: Uri
) -> None:
    library = make_library(config)

    result = library.lookup(track_uri)

    assert len(result) == 1
    track = result[0]
    assert track.uri == track_uri
    assert track.length == 4406


@pytest.fixture
def media_reader(config: dict[str, Any], mocker: MockerFixture) -> mock.Mock:
    config["stream"]["protocols"] = ["http"]
    media_reader = mock.Mock(spec=MediaReader)
    mocker.patch.object(MediaReader, "create", return_value=media_reader)
    return media_reader


def test_lookup_gives_metadata_of_playback_target_under_original_uri(
    config: dict[str, Any], media_reader: mock.Mock
) -> None:
    media_reader.find_playback_target.return_value = PlaybackTarget(
        uri="http://example.com/stream.mp3",
        info=MediaInfo(
            track=Track(uri="http://example.com/stream.mp3", name="a stream"),
            playable=True,
            seekable=False,
        ),
        entry=None,
    )
    library = make_library(config)

    result = library.lookup(Uri("http://example.com/listen.m3u"))

    media_reader.find_playback_target.assert_called_once_with(
        "http://example.com/listen.m3u", is_uri_allowed=mock.ANY
    )
    assert result == [Track(uri="http://example.com/listen.m3u", name="a stream")]


def test_lookup_of_unverified_playback_target_gives_track_with_only_uri(
    config: dict[str, Any], media_reader: mock.Mock
) -> None:
    media_reader.find_playback_target.return_value = PlaybackTarget(
        uri="http://example.com/stream.mp3", info=None, entry=None
    )
    library = make_library(config)

    result = library.lookup(Uri("http://example.com/listen.m3u"))

    assert result == [Track(uri="http://example.com/listen.m3u")]


def test_lookup_with_no_playback_target_gives_track_with_only_uri(
    config: dict[str, Any], media_reader: mock.Mock
) -> None:
    media_reader.find_playback_target.return_value = None
    library = make_library(config)

    result = library.lookup(Uri("http://example.com/listen.m3u"))

    assert result == [Track(uri="http://example.com/listen.m3u")]


def test_lookup_does_not_read_playlist_entry_with_scheme_not_in_protocols(
    config: dict[str, Any], httpx_mock: HTTPXMock
) -> None:
    playlist_uri = Uri("http://example.com/listen.m3u")
    file_uri = paths.path_to_uri(path_to_data_dir("scanner/simple/song1.ogg"))
    config["stream"]["protocols"] = ["http"]
    httpx_mock.add_response(url=playlist_uri, text=f"#EXTM3U\n{file_uri}\n")
    library = make_library(config)

    assert library.lookup(playlist_uri) == [Track(uri=playlist_uri)]
