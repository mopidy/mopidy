from unittest import mock

import pytest

from mopidy._exts.stream import actor
from mopidy._lib import paths
from mopidy.models import Track
from tests import path_to_data_dir


@pytest.fixture
def config():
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
def audio():
    return mock.Mock()


@pytest.fixture
def track_uri():
    return paths.path_to_uri(path_to_data_dir("song1.wav"))


def test_lookup_ignores_unknown_scheme(audio, config):
    backend = actor.StreamBackend(audio=audio, config=config)
    assert backend.library.lookup("http://example.com") == []


def test_lookup_respects_blacklist(audio, config, track_uri):
    config["stream"]["metadata_blacklist"].append(track_uri)
    backend = actor.StreamBackend(audio=audio, config=config)

    assert backend.library.lookup(track_uri) == [Track(uri=track_uri)]


def test_lookup_respects_blacklist_globbing(audio, config, track_uri):
    blacklist_glob = paths.path_to_uri(path_to_data_dir("")) + "*"
    config["stream"]["metadata_blacklist"].append(blacklist_glob)
    backend = actor.StreamBackend(audio=audio, config=config)

    assert backend.library.lookup(track_uri) == [Track(uri=track_uri)]


def test_lookup_converts_uri_metadata_to_track(audio, config, track_uri):
    backend = actor.StreamBackend(audio=audio, config=config)

    result = backend.library.lookup(track_uri)

    assert len(result) == 1
    track = result[0]
    assert track.uri == track_uri
    assert track.length == 4406


def test_lookup_does_not_read_playlist_entry_with_scheme_not_in_protocols(
    audio, config, httpx_mock
):
    # GStreamer cannot connect to this port, so no network access is necessary.
    playlist_uri = "http://127.0.0.1:1/listen.m3u"
    file_uri = paths.path_to_uri(path_to_data_dir("scanner/simple/song1.ogg"))
    config["stream"]["protocols"] = ["http"]
    httpx_mock.add_response(url=playlist_uri, text=f"#EXTM3U\n{file_uri}\n")
    backend = actor.StreamBackend(audio=audio, config=config)

    assert backend.library.lookup(playlist_uri) == [Track(uri=playlist_uri)]
