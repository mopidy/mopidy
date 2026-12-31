from unittest import mock

import pytest

from mopidy._exts.file import backend
from mopidy._lib import paths
from tests import path_to_data_dir


@pytest.fixture
def media_dirs():
    return [str(path_to_data_dir("scanner"))]


@pytest.fixture
def playback(config):
    return backend.FileBackend(audio=mock.Mock(), config=config).playback


def test_translate_uri_of_file_in_media_dirs(playback):
    uri = paths.path_to_uri(path_to_data_dir("scanner/simple/song1.ogg"))

    assert playback.translate_uri(uri) == uri


@pytest.mark.parametrize(
    "uri",
    [
        paths.path_to_uri(path_to_data_dir("song1.wav")),
        paths.path_to_uri(path_to_data_dir("scanner")) + "/%2E%2E/song1.wav",
    ],
)
def test_translate_uri_rejects_file_outside_media_dirs(playback, uri, caplog):
    assert playback.translate_uri(uri) is None
    assert "Rejected attempt to play path" in caplog.text
