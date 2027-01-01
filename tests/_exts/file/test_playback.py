from pathlib import Path
from typing import cast

import pykka
import pytest
from pytest_httpx import HTTPXMock

from mopidy._exts.file import backend
from mopidy._lib import paths
from mopidy.audio._api import AudioProxy
from mopidy.backend import BackendActor, PlaybackProvider
from mopidy.backend._start import start_backend_actor
from mopidy.config import Config
from mopidy.models import Track
from mopidy.testing._audio import DummyAudio
from mopidy.types import PlaybackState, Uri
from tests import path_to_data_dir


@pytest.fixture
def media_dirs(tmp_path: Path) -> list[str]:
    return [str(path_to_data_dir("")), str(tmp_path)]


@pytest.fixture
def provider(config: Config) -> PlaybackProvider:
    playback = backend.FileBackend(config=config).playback
    assert playback
    return playback


@pytest.fixture
def track_uri() -> Uri:
    return paths.path_to_uri(path_to_data_dir("song1.wav"))


def test_translate_uri_of_audio_file(
    provider: PlaybackProvider, track_uri: Uri
) -> None:
    assert provider.translate_uri(track_uri) == track_uri


@pytest.mark.parametrize("metadata_timeout", [0])
def test_translate_uri_of_audio_file_does_not_read_metadata(
    provider: PlaybackProvider, track_uri: Uri
) -> None:
    assert provider.translate_uri(track_uri) == track_uri


@pytest.mark.parametrize("read_metadata", [True, False])
def test_translate_uri_of_playlist_document(
    provider: PlaybackProvider, tmp_path: Path, track_uri: Uri
) -> None:
    missing_uri = paths.path_to_uri(tmp_path / "no-such-file.ogg")
    playlist_path = tmp_path / "radio.pls"
    playlist_path.write_text(
        f"[playlist]\nNumberOfEntries=2\nFile1={missing_uri}\nFile2={track_uri}\n"
    )

    assert provider.translate_uri(paths.path_to_uri(playlist_path)) == track_uri


def test_translate_uri_of_file_that_cannot_be_read(
    provider: PlaybackProvider, tmp_path: Path
) -> None:
    missing_uri = paths.path_to_uri(tmp_path / "no-such-file.ogg")

    assert provider.translate_uri(missing_uri) is None


def test_started_backend_plays_audio_file(config: Config, track_uri: Uri) -> None:
    audio = cast(AudioProxy, DummyAudio.start().proxy())
    try:
        proxy = start_backend_actor(
            cast(type[BackendActor], backend.FileBackend),
            config=config,
            audio=audio,
        )

        assert proxy.playback.change_track(Track(uri=track_uri)).get() is True
        assert proxy.playback.play().get() is True

        assert audio.state.get() == PlaybackState.PLAYING
    finally:
        pykka.ActorRegistry.stop_all()


@pytest.mark.parametrize(
    ("stream_protocols", "expected"),
    [
        (["http"], "http://127.0.0.1:1/stream.mp3"),
        (["https"], None),
        (None, None),
    ],
)
@pytest.mark.httpx_mock(assert_all_responses_were_requested=False)
def test_translate_uri_of_playlist_document_with_radio_stream(
    provider: PlaybackProvider,
    tmp_path: Path,
    httpx_mock: HTTPXMock,
    expected: str | None,
) -> None:
    # GStreamer cannot connect to this port, so no network access is necessary.
    stream_uri = "http://127.0.0.1:1/stream.mp3"
    httpx_mock.add_response(url=stream_uri, content=b"\x00\x01")
    playlist_path = tmp_path / "radio.m3u"
    playlist_path.write_text(f"#EXTM3U\n{stream_uri}\n")

    assert provider.translate_uri(paths.path_to_uri(playlist_path)) == expected


class TestOutsideMediaDirs:
    @pytest.fixture
    def media_dirs(self, tmp_path: Path) -> list[str]:
        return [str(path_to_data_dir("scanner")), str(tmp_path)]

    @pytest.fixture
    def stream_protocols(self) -> list[str]:
        return ["file", "http"]

    @pytest.mark.parametrize(
        "uri",
        [
            paths.path_to_uri(path_to_data_dir("song1.wav")),
            paths.path_to_uri(path_to_data_dir("scanner")) + "/%2E%2E/song1.wav",
        ],
    )
    def test_translate_uri_rejects_file(
        self, provider: PlaybackProvider, uri: Uri, caplog: pytest.LogCaptureFixture
    ) -> None:
        assert provider.translate_uri(uri) is None
        assert "Rejected attempt to play path" in caplog.text

    @pytest.mark.parametrize("scheme", ["file", "FILE", "pushfile"])
    def test_playlist_entry_is_not_read(
        self, config: Config, tmp_path: Path, scheme: str
    ) -> None:
        playlist_path = tmp_path / "radio.m3u"
        playlist_path.write_text(
            f"#EXTM3U\n{scheme}://{path_to_data_dir('song1.wav')}\n"
        )
        playlist_uri = paths.path_to_uri(playlist_path)
        file_backend = backend.FileBackend(config=config)

        assert file_backend.playback
        assert file_backend.playback.translate_uri(playlist_uri) is None
        assert file_backend.library
        assert file_backend.library.lookup(playlist_uri) == [
            Track(uri=playlist_uri, name="radio.m3u")
        ]
