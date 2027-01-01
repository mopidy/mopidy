from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Never

import httpx
import pytest
from pytest_httpx import HTTPXMock
from pytest_mock import MockerFixture

from mopidy._lib.gi import Gst
from mopidy._lib.paths import path_to_uri
from mopidy.config import Config
from mopidy.media import (
    MediaInfo,
    MediaReader,
    MediaReaderError,
    PlaybackTarget,
    PlaylistEntry,
)
from mopidy.models import Track
from mopidy.types import DurationMs, Uri
from tests import path_to_data_dir

CONFIG = Config({"proxy": {}})


@pytest.fixture
def media_reader() -> Iterator[MediaReader]:
    with MediaReader.create(config=CONFIG, timeout=DurationMs(1000)) as media_reader:
        yield media_reader


class FakeMediaInfoReader:
    def __init__(self, results: dict[str, MediaInfo | Exception] | None = None) -> None:
        self.results: dict[str, MediaInfo | Exception] = results or {}
        self.uris: list[Uri] = []

    def read_media_info(self, uri: Uri, *, timeout: DurationMs) -> MediaInfo:
        self.uris.append(uri)
        result = self.results.get(uri, MediaReaderError(f"Cannot read {uri}"))
        if isinstance(result, Exception):
            raise result
        return result


@pytest.fixture
def media_info_reader() -> FakeMediaInfoReader:
    return FakeMediaInfoReader()


@pytest.fixture
def fake_media_reader(media_info_reader: FakeMediaInfoReader) -> Iterator[MediaReader]:
    with MediaReader(
        media_info_reader=media_info_reader,
        timeout=DurationMs(1000),
    ) as media_reader:
        yield media_reader


def entry(uri: str, name: str | None = None) -> PlaylistEntry:
    return PlaylistEntry(track=Track(uri=uri, name=name), alternatives=(uri,))


class AudioStream(httpx.SyncByteStream):
    def __iter__(self) -> Iterator[bytes]:
        while True:
            yield b"\xff\xfb\x90\x00" * 1024


def playable(uri: str) -> MediaInfo:
    return MediaInfo(track=Track(uri=uri), playable=True, seekable=False)


def uri_of(name: str) -> Uri:
    return path_to_uri(path_to_data_dir(name))


@pytest.fixture
def without_plugin_features() -> Iterator[Callable[..., None]]:
    """Give a function that hides GStreamer plugin features from autoplugging."""
    ranks: dict[Gst.PluginFeature, int] = {}

    def hide(*features: Gst.PluginFeature) -> None:
        for feature in features:
            ranks.setdefault(feature, feature.get_rank())
            feature.set_rank(Gst.Rank.NONE)

    yield hide

    for feature, rank in ranks.items():
        feature.set_rank(rank)


def test_create_gives_a_reader_that_can_close() -> None:
    media_reader = MediaReader.create(config=CONFIG, timeout=DurationMs(1000))

    assert isinstance(media_reader, MediaReader)
    media_reader.close()


def test_create_uses_the_proxy_config(httpx_mock: HTTPXMock) -> None:
    config = Config({"proxy": {"hostname": "proxy.example.com", "port": 8080}})
    httpx_mock.add_response(
        url="http://example.com/radio.m3u",
        proxy_url="http://proxy.example.com:8080/",
        text="stream.mp3\n",
    )

    with MediaReader.create(config=config, timeout=DurationMs(1000)) as media_reader:
        media_reader.read_playlist_entries(Uri("http://example.com/radio.m3u"))

    request = httpx_mock.get_request()
    assert request is not None
    assert request.headers["user-agent"].startswith("Mopidy/")


def test_reader_is_a_context_manager() -> None:
    with MediaReader.create(config=CONFIG, timeout=DurationMs(1000)) as media_reader:
        info = media_reader.read_media_info(uri_of("scanner/simple/song1.ogg"))

    assert info.playable is True


@pytest.mark.parametrize(
    ("name", "length"),
    [
        ("scanner/simple/song1.mp3", 4608),
        ("scanner/simple/song1.ogg", 4704),
    ],
)
def test_read_media_info_of_audio_file(
    media_reader: MediaReader, name: str, length: int
) -> None:
    uri = uri_of(name)

    info = media_reader.read_media_info(uri)

    assert info.playable is True
    assert info.seekable is True
    assert info.track.uri == uri
    assert info.track.length == length
    assert info.track.name == "trackname"
    assert info.track.album is not None
    assert info.track.album.name == "albumname"
    assert [artist.name for artist in info.track.artists] == ["name"]


def test_read_media_info_of_file_with_audio_and_video(
    media_reader: MediaReader,
) -> None:
    info = media_reader.read_media_info(uri_of("scanner/audio-and-video.ogg"))

    assert info.playable is True
    assert info.track.name == "trackname"
    assert info.track.length == 1000


def test_read_media_info_of_flac_file_with_embedded_image(
    media_reader: MediaReader,
) -> None:
    uri = uri_of("scanner/embedded-image.flac")

    info = media_reader.read_media_info(uri)

    assert info.playable is True
    assert info.track.name == "embedded"
    assert info.track.length == 400
    assert [image.data for image in info.images] == [
        path_to_data_dir("scanner/image/test.png").read_bytes()
    ]


def test_read_media_info_without_a_demuxer_is_not_playable(
    media_reader: MediaReader, without_plugin_features: Callable[..., None]
) -> None:
    demuxer = Gst.ElementFactory.find("oggdemux")
    assert demuxer is not None
    without_plugin_features(demuxer)

    info = media_reader.read_media_info(uri_of("scanner/simple/song1.ogg"))

    assert info.playable is False


def test_read_media_info_without_a_decoder_is_not_playable(
    media_reader: MediaReader, without_plugin_features: Callable[..., None]
) -> None:
    caps = Gst.Caps.from_string("audio/x-vorbis")
    assert caps is not None
    decoders = Gst.ElementFactory.list_filter(
        Gst.ElementFactory.list_get_elements(
            Gst.ELEMENT_FACTORY_TYPE_DECODER | Gst.ELEMENT_FACTORY_TYPE_MEDIA_AUDIO,
            Gst.Rank.NONE,
        ),
        caps,
        Gst.PadDirection.SINK,
        subsetonly=False,
    )
    assert decoders
    without_plugin_features(*decoders)

    info = media_reader.read_media_info(uri_of("scanner/simple/song1.ogg"))

    assert info.playable is False


def test_read_media_info_of_raw_audio_is_playable(media_reader: MediaReader) -> None:
    info = media_reader.read_media_info(uri_of("song1.wav"))

    assert info.playable is True


def test_read_media_info_of_text_file_is_not_playable(
    media_reader: MediaReader,
) -> None:
    try:
        info = media_reader.read_media_info(uri_of("scanner/plain.txt"))
    except MediaReaderError:
        return

    assert info.playable is False


def test_read_media_info_of_missing_file_raises(media_reader: MediaReader) -> None:
    with pytest.raises(MediaReaderError):
        media_reader.read_media_info(uri_of("scanner/no-such-file.ogg"))


def test_read_media_info_of_unknown_scheme_raises(media_reader: MediaReader) -> None:
    with pytest.raises(MediaReaderError):
        media_reader.read_media_info(Uri("no-such-scheme:foo"))


def test_read_media_info_raises_on_timeout(media_reader: MediaReader) -> None:
    with pytest.raises(MediaReaderError, match="Timeout"):
        media_reader.read_media_info(
            uri_of("scanner/simple/song1.ogg"), timeout=DurationMs(0)
        )


def test_read_playlist_entries_over_http(
    fake_media_reader: MediaReader, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_response(
        url="http://example.com/radio.pls",
        text="[playlist]\nFile1=http://example.com/stream\nTitle1=Radio\n",
        headers={"content-type": "audio/x-scpls"},
    )

    entries = fake_media_reader.read_playlist_entries(
        Uri("http://example.com/radio.pls")
    )

    assert entries == (entry("http://example.com/stream", name="Radio"),)


def test_read_playlist_entries_joins_relative_entries_with_the_uri(
    fake_media_reader: MediaReader, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_response(url="http://example.com/a/radio.m3u", text="stream.mp3\n")

    entries = fake_media_reader.read_playlist_entries(
        Uri("http://example.com/a/radio.m3u")
    )

    assert entries == (entry("http://example.com/a/stream.mp3"),)


def test_read_playlist_entries_stops_reading_the_body_if_it_is_not_text(
    fake_media_reader: MediaReader, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_response(
        url="http://example.com/stream",
        stream=AudioStream(),
        headers={"content-type": "application/octet-stream"},
    )

    entries = fake_media_reader.read_playlist_entries(Uri("http://example.com/stream"))

    assert entries == ()


def test_read_playlist_entries_of_file(
    fake_media_reader: MediaReader, tmp_path: Path
) -> None:
    path = tmp_path / "radio.m3u"
    path.write_text("#EXTM3U\n#EXTINF:-1,Radio\nhttp://example.com/stream\n")

    entries = fake_media_reader.read_playlist_entries(path_to_uri(path))

    assert entries == (entry("http://example.com/stream", name="Radio"),)


def test_read_playlist_entries_of_missing_file_raises(
    fake_media_reader: MediaReader, tmp_path: Path
) -> None:
    with pytest.raises(MediaReaderError):
        fake_media_reader.read_playlist_entries(path_to_uri(tmp_path / "missing.m3u"))


def test_read_playlist_entries_of_other_scheme_raises(
    fake_media_reader: MediaReader,
) -> None:
    with pytest.raises(MediaReaderError, match="scheme 'rtsp'"):
        fake_media_reader.read_playlist_entries(Uri("rtsp://example.com/radio.m3u"))


def test_read_playlist_entries_raises_on_http_error_status(
    fake_media_reader: MediaReader, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_response(url="http://example.com/radio.m3u", status_code=404)

    with pytest.raises(MediaReaderError, match="HTTP 404"):
        fake_media_reader.read_playlist_entries(Uri("http://example.com/radio.m3u"))


def test_read_playlist_entries_raises_when_the_connection_fails(
    fake_media_reader: MediaReader, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_exception(httpx.ConnectError("Kaboom"))

    with pytest.raises(MediaReaderError, match="Kaboom"):
        fake_media_reader.read_playlist_entries(Uri("http://example.com/radio.m3u"))


def test_read_playlist_entries_raises_on_timeout(
    fake_media_reader: MediaReader, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_response(url="http://example.com/radio.m3u", text="stream.mp3\n")

    with pytest.raises(MediaReaderError, match="Timeout"):
        fake_media_reader.read_playlist_entries(
            Uri("http://example.com/radio.m3u"), timeout=DurationMs(0)
        )


def test_read_playlist_entries_raises_if_the_document_is_too_large(
    fake_media_reader: MediaReader,
    httpx_mock: HTTPXMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("mopidy.media._fetch._MAX_DOCUMENT_SIZE", 100)
    httpx_mock.add_response(
        url="http://example.com/radio.m3u",
        text="stream.mp3\n" * 10,
    )

    with pytest.raises(MediaReaderError, match="larger than"):
        fake_media_reader.read_playlist_entries(Uri("http://example.com/radio.m3u"))


def test_read_playlist_entries_of_file_raises_if_the_document_is_too_large(
    fake_media_reader: MediaReader, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("mopidy.media._fetch._MAX_DOCUMENT_SIZE", 100)
    path = tmp_path / "radio.m3u"
    path.write_text("stream.mp3\n" * 10)

    with pytest.raises(MediaReaderError, match="larger than"):
        fake_media_reader.read_playlist_entries(path_to_uri(path))


def test_find_playback_target_of_playable_uri(
    fake_media_reader: MediaReader, media_info_reader: FakeMediaInfoReader
) -> None:
    media_info_reader.results["rtsp://example.com/stream"] = playable(
        "rtsp://example.com/stream"
    )

    target = fake_media_reader.find_playback_target(
        Uri("rtsp://example.com/stream"), is_uri_allowed=None
    )

    assert target == PlaybackTarget(
        uri="rtsp://example.com/stream",
        info=playable("rtsp://example.com/stream"),
        entry=None,
    )


def test_find_playback_target_stops_reading_the_body_if_it_is_not_text(
    fake_media_reader: MediaReader,
    media_info_reader: FakeMediaInfoReader,
    httpx_mock: HTTPXMock,
) -> None:
    httpx_mock.add_response(
        url="http://example.com/stream",
        stream=AudioStream(),
        headers={"content-type": "application/octet-stream"},
    )
    media_info_reader.results["http://example.com/stream"] = playable(
        "http://example.com/stream"
    )

    target = fake_media_reader.find_playback_target(
        Uri("http://example.com/stream"), is_uri_allowed=None
    )

    assert target is not None
    assert target.info == playable("http://example.com/stream")


def test_find_playback_target_tries_the_next_entry(
    fake_media_reader: MediaReader,
    media_info_reader: FakeMediaInfoReader,
    httpx_mock: HTTPXMock,
) -> None:
    httpx_mock.add_response(
        url="http://example.com/radio.pls",
        text=(
            "[playlist]\n"
            "File1=http://down.example.com/stream\n"
            "File2=http://up.example.com/stream\n"
        ),
        headers={"content-type": "audio/x-scpls"},
    )
    httpx_mock.add_exception(
        httpx.ConnectError("Kaboom"), url="http://down.example.com/stream"
    )
    httpx_mock.add_response(
        url="http://up.example.com/stream",
        headers={"content-type": "audio/mpeg"},
    )
    media_info_reader.results["http://up.example.com/stream"] = playable(
        "http://up.example.com/stream"
    )

    target = fake_media_reader.find_playback_target(
        Uri("http://example.com/radio.pls"), is_uri_allowed=None
    )

    assert target == PlaybackTarget(
        uri="http://up.example.com/stream",
        info=playable("http://up.example.com/stream"),
        entry=entry("http://up.example.com/stream"),
    )


def test_find_playback_target_tries_the_next_alternative(
    fake_media_reader: MediaReader,
    media_info_reader: FakeMediaInfoReader,
    httpx_mock: HTTPXMock,
) -> None:
    httpx_mock.add_response(
        url="http://example.com/radio.xspf",
        text=(
            '<playlist version="1" xmlns="http://xspf.org/ns/0/"><trackList>'
            "<track>"
            "<location>http://down.example.com/stream</location>"
            "<location>http://up.example.com/stream</location>"
            "</track>"
            "</trackList></playlist>"
        ),
        headers={"content-type": "application/xspf+xml"},
    )
    httpx_mock.add_response(url="http://down.example.com/stream", status_code=503)
    httpx_mock.add_response(
        url="http://up.example.com/stream",
        headers={"content-type": "audio/mpeg"},
    )
    media_info_reader.results["http://up.example.com/stream"] = playable(
        "http://up.example.com/stream"
    )

    target = fake_media_reader.find_playback_target(
        Uri("http://example.com/radio.xspf"), is_uri_allowed=None
    )

    assert target is not None
    assert target.uri == "http://up.example.com/stream"
    assert target.entry is not None
    assert target.entry.alternatives == (
        "http://down.example.com/stream",
        "http://up.example.com/stream",
    )


def test_find_playback_target_goes_into_nested_playlist_documents(
    fake_media_reader: MediaReader,
    media_info_reader: FakeMediaInfoReader,
    httpx_mock: HTTPXMock,
) -> None:
    httpx_mock.add_response(
        url="http://example.com/radio.pls",
        text="[playlist]\nFile1=http://example.com/radio.m3u\n",
    )
    httpx_mock.add_response(
        url="http://example.com/radio.m3u",
        text="#EXTM3U\n#EXTINF:-1,Radio\nhttp://example.com/stream\n",
    )
    httpx_mock.add_response(
        url="http://example.com/stream",
        headers={"content-type": "audio/mpeg"},
    )
    media_info_reader.results["http://example.com/stream"] = playable(
        "http://example.com/stream"
    )

    target = fake_media_reader.find_playback_target(
        Uri("http://example.com/radio.pls"), is_uri_allowed=None
    )

    assert target == PlaybackTarget(
        uri="http://example.com/stream",
        info=playable("http://example.com/stream"),
        entry=entry("http://example.com/stream", name="Radio"),
    )


def test_find_playback_target_skips_a_uri_that_was_tried_before(
    fake_media_reader: MediaReader,
    media_info_reader: FakeMediaInfoReader,
    httpx_mock: HTTPXMock,
) -> None:
    httpx_mock.add_response(
        url="http://example.com/radio.m3u",
        text="#EXTM3U\nhttp://example.com/radio.m3u\nhttp://example.com/stream\n",
        is_reusable=True,
    )
    httpx_mock.add_response(
        url="http://example.com/stream",
        headers={"content-type": "audio/mpeg"},
    )
    media_info_reader.results["http://example.com/stream"] = playable(
        "http://example.com/stream"
    )

    target = fake_media_reader.find_playback_target(
        Uri("http://example.com/radio.m3u"), is_uri_allowed=None
    )

    assert target is not None
    assert target.uri == "http://example.com/stream"
    assert len(httpx_mock.get_requests(url="http://example.com/radio.m3u")) == 1


def test_find_playback_target_stops_at_the_deadline(
    media_info_reader: FakeMediaInfoReader, httpx_mock: HTTPXMock, mocker: MockerFixture
) -> None:
    httpx_mock.add_response(
        url="http://example.com/radio.m3u",
        text="#EXTM3U\nhttp://example.com/a\nhttp://example.com/b\n",
    )
    monotonic = mocker.patch("time.monotonic", return_value=0)

    def pass_the_deadline(request: httpx.Request) -> Never:
        monotonic.return_value = 10
        raise httpx.ConnectError(request=request, message="Kaboom")

    httpx_mock.add_callback(pass_the_deadline, url="http://example.com/a")

    with MediaReader(
        media_info_reader=media_info_reader, timeout=DurationMs(1000)
    ) as media_reader:
        target = media_reader.find_playback_target(
            Uri("http://example.com/radio.m3u"), is_uri_allowed=None
        )

    assert target is None
    assert [str(request.url) for request in httpx_mock.get_requests()] == [
        "http://example.com/radio.m3u",
        "http://example.com/a",
    ]


def test_find_playback_target_reads_media_info_of_hls(
    fake_media_reader: MediaReader,
    media_info_reader: FakeMediaInfoReader,
    httpx_mock: HTTPXMock,
) -> None:
    httpx_mock.add_response(
        url="http://example.com/radio.m3u8",
        text="#EXTM3U\n#EXT-X-TARGETDURATION:10\n#EXTINF:10,\nsegment1.aac\n",
        headers={"content-type": "application/vnd.apple.mpegurl"},
    )
    media_info_reader.results["http://example.com/radio.m3u8"] = playable(
        "http://example.com/radio.m3u8"
    )

    target = fake_media_reader.find_playback_target(
        Uri("http://example.com/radio.m3u8"), is_uri_allowed=None
    )

    assert target == PlaybackTarget(
        uri="http://example.com/radio.m3u8",
        info=playable("http://example.com/radio.m3u8"),
        entry=None,
    )


def test_find_playback_target_reads_media_info_of_file_that_is_not_a_playlist(
    fake_media_reader: MediaReader, media_info_reader: FakeMediaInfoReader
) -> None:
    uri = uri_of("song1.wav")
    media_info_reader.results[uri] = playable(uri)

    target = fake_media_reader.find_playback_target(uri, is_uri_allowed=None)

    assert target == PlaybackTarget(uri=uri, info=playable(uri), entry=None)


def test_find_playback_target_reads_media_info_if_the_fetch_fails(
    fake_media_reader: MediaReader,
    media_info_reader: FakeMediaInfoReader,
    httpx_mock: HTTPXMock,
) -> None:
    httpx_mock.add_exception(
        httpx.RemoteProtocolError("illegal status line: bytearray(b'ICY 200 OK')"),
        url="http://example.com/stream",
    )
    media_info_reader.results["http://example.com/stream"] = playable(
        "http://example.com/stream"
    )

    target = fake_media_reader.find_playback_target(
        Uri("http://example.com/stream"), is_uri_allowed=None
    )

    assert target is not None
    assert target.info == playable("http://example.com/stream")


def test_find_playback_target_gives_unverified_target_if_uri_cannot_be_read(
    fake_media_reader: MediaReader, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_response(url="http://example.com/stream", text="not a playlist")

    target = fake_media_reader.find_playback_target(
        Uri("http://example.com/stream"), is_uri_allowed=None
    )

    assert target == PlaybackTarget(
        uri="http://example.com/stream", info=None, entry=None
    )


def test_find_playback_target_gives_none_if_uri_without_content_cannot_be_read(
    fake_media_reader: MediaReader,
) -> None:
    target = fake_media_reader.find_playback_target(
        Uri("rtsp://example.com/stream"), is_uri_allowed=None
    )

    assert target is None


def test_find_playback_target_gives_none_if_nothing_is_found(
    fake_media_reader: MediaReader, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_response(url="http://example.com/radio.m3u", status_code=404)

    target = fake_media_reader.find_playback_target(
        Uri("http://example.com/radio.m3u"), is_uri_allowed=None
    )

    assert target is None


def test_find_playback_target_skips_uris_that_are_not_allowed(
    fake_media_reader: MediaReader,
    media_info_reader: FakeMediaInfoReader,
    httpx_mock: HTTPXMock,
) -> None:
    stream_uri = "http://example.com/stream.mp3"
    httpx_mock.add_response(
        url="http://example.com/radio.m3u",
        text="#EXTM3U\nhttp://example.com/nested.m3u\n",
    )
    httpx_mock.add_response(
        url="http://example.com/nested.m3u",
        text=f"#EXTM3U\nfile:///media/secret.ogg\n{stream_uri}\n",
    )
    httpx_mock.add_response(url=stream_uri, stream=AudioStream())
    media_info_reader.results = {
        "file:///media/secret.ogg": playable("file:///media/secret.ogg"),
        stream_uri: playable(stream_uri),
    }

    target = fake_media_reader.find_playback_target(
        Uri("http://example.com/radio.m3u"),
        is_uri_allowed=lambda uri: uri.startswith("http:"),
    )

    assert target is not None
    assert target.uri == stream_uri
    assert media_info_reader.uris == [stream_uri]


def test_find_playback_target_gives_none_if_the_uri_is_not_allowed(
    fake_media_reader: MediaReader, media_info_reader: FakeMediaInfoReader
) -> None:
    target = fake_media_reader.find_playback_target(
        uri_of("scanner/simple/song1.ogg"), is_uri_allowed=lambda _uri: False
    )

    assert target is None
    assert media_info_reader.uris == []
