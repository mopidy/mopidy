from pathlib import Path

import pytest

from mopidy._lib import paths
from mopidy.backend import LibraryProvider
from mopidy.models import Track
from mopidy.types import Uri
from tests import path_to_data_dir


@pytest.mark.parametrize(
    "track_uri",
    [
        paths.path_to_uri(path_to_data_dir("song1.wav")),
    ],
)
def test_lookup(provider: LibraryProvider, track_uri: Uri) -> None:
    result = provider.lookup(track_uri)

    assert len(result) == 1
    track = result[0]
    assert track.uri == track_uri
    assert track.length == 4406
    assert track.name == "song1.wav"


def test_lookup_of_file_with_tags(provider: LibraryProvider) -> None:
    track_uri = paths.path_to_uri(path_to_data_dir("scanner/simple/song1.ogg"))

    result = provider.lookup(track_uri)

    assert len(result) == 1
    track = result[0]
    assert track.uri == track_uri
    assert track.length == 4704
    assert track.name == "trackname"


@pytest.mark.parametrize("read_metadata", [False])
def test_lookup_without_reading_metadata(
    provider: LibraryProvider, caplog: pytest.LogCaptureFixture
) -> None:
    track_uri = paths.path_to_uri(path_to_data_dir("scanner/simple/song1.ogg"))

    result = provider.lookup(track_uri)

    assert result == [Track(uri=track_uri, name="song1.ogg")]
    assert "Failed looking up" not in caplog.text


def test_lookup_of_file_that_cannot_be_read(provider: LibraryProvider) -> None:
    track_uri = paths.path_to_uri(path_to_data_dir("no-such-file.ogg"))

    result = provider.lookup(track_uri)

    assert len(result) == 1
    track = result[0]
    assert track.uri == track_uri
    assert track.length is None
    assert track.name == "no-such-file.ogg"


@pytest.fixture
def media_dirs(tmp_path: Path) -> list[str]:
    return [str(path_to_data_dir("")), str(tmp_path)]


@pytest.fixture
def track_uri() -> Uri:
    return paths.path_to_uri(path_to_data_dir("song1.wav"))


@pytest.mark.parametrize(
    ("filename", "content"),
    [
        ("radio.pls", "[playlist]\nNumberOfEntries=1\nFile1={track_uri}\n"),
        ("radio.m3u", "{track_uri}\n"),
        ("radio.m3u8", "#EXTM3U\n{track_uri}\n"),
        ("RADIO.PLS", "[playlist]\nNumberOfEntries=1\nFile1={track_uri}\n"),
        ("radio.txt", "[playlist]\nNumberOfEntries=1\nFile1={track_uri}\n"),
    ],
)
def test_lookup_of_playlist_document(
    provider: LibraryProvider,
    tmp_path: Path,
    track_uri: Uri,
    filename: str,
    content: str,
) -> None:
    playlist_path = tmp_path / filename
    playlist_path.write_text(content.format(track_uri=track_uri))
    playlist_uri = paths.path_to_uri(playlist_path)

    result = provider.lookup(playlist_uri)

    assert len(result) == 1
    track = result[0]
    assert track.uri == playlist_uri
    assert track.length == 4406
    assert track.name == filename


def test_lookup_of_playlist_document_skips_entries_that_cannot_be_read(
    provider: LibraryProvider, tmp_path: Path, track_uri: Uri
) -> None:
    missing_uri = paths.path_to_uri(tmp_path / "no-such-file.ogg")
    playlist_path = tmp_path / "radio.m3u"
    playlist_path.write_text(f"{missing_uri}\n{track_uri}\n")
    playlist_uri = paths.path_to_uri(playlist_path)

    result = provider.lookup(playlist_uri)

    assert len(result) == 1
    track = result[0]
    assert track.uri == playlist_uri
    assert track.length == 4406


def test_lookup_of_empty_playlist_document(
    provider: LibraryProvider, tmp_path: Path
) -> None:
    playlist_path = tmp_path / "empty.pls"
    playlist_path.write_text("")
    playlist_uri = paths.path_to_uri(playlist_path)

    result = provider.lookup(playlist_uri)

    assert len(result) == 1
    track = result[0]
    assert track.uri == playlist_uri
    assert track.length is None
    assert track.name == "empty.pls"


def test_lookup_rejects_file_outside_media_dirs(
    provider: LibraryProvider, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    path = tmp_path.parent / "secret.ogg"

    assert provider.lookup(paths.path_to_uri(path)) == []
    assert "Rejected attempt to look up path" in caplog.text
