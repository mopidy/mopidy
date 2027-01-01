# The module under test is deprecated.
# ty: ignore[deprecated]

from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import Any

import pytest
from pytest_mock import MockerFixture

from mopidy import exceptions
from mopidy._lib.paths import path_to_uri
from mopidy.audio.scan import Scanner, _Result
from tests import path_to_data_dir

type ScanFunc = Callable[[Iterable[Path]], None]


def make_scanner(**kwargs: Any) -> Scanner:
    with pytest.deprecated_call(
        match=r"mopidy\.media\.MediaReader\.read_media_info\(\)"
    ):
        return Scanner(**kwargs)


def find(path: str) -> Iterator[Path]:
    dir_path = path_to_data_dir(path)
    if not dir_path.is_dir():
        return
    for file_path in dir_path.iterdir():
        yield dir_path / file_path


@pytest.fixture
def result() -> dict[Path, _Result]:
    return {}


@pytest.fixture
def errors() -> dict[Path, exceptions.ScannerError]:
    return {}


@pytest.fixture
def scan(
    result: dict[Path, _Result], errors: dict[Path, exceptions.ScannerError]
) -> ScanFunc:
    def scan(paths: Iterable[Path]) -> None:
        scanner = make_scanner()
        for path in paths:
            uri = path_to_uri(path)
            try:
                result[path] = scanner.scan(uri)
            except exceptions.ScannerError as error:
                errors[path] = error

    return scan


def check(result: dict[Path, _Result], name: str, key: str, value: list[Any]) -> None:
    assert result[path_to_data_dir(name)].tags[key] == value


def check_if_missing_plugin(result: dict[Path, _Result]) -> None:
    for path, scan_result in result.items():
        if path.suffix != ".mp3":
            continue
        if not scan_result.playable and scan_result.mime == "audio/mpeg":
            msg = "Missing MP3 support?"
            pytest.skip(msg)


def test_result_carries_the_scanned_uri(
    scan: ScanFunc, result: dict[Path, _Result]
) -> None:
    scan(find("scanner/simple"))

    ogg = path_to_data_dir("scanner/simple/song1.ogg")
    assert result[ogg].uri == path_to_uri(ogg)


def test_tags_is_set(scan: ScanFunc, result: dict[Path, _Result]) -> None:
    scan(find("scanner/simple"))

    assert next(iter(result.values())).tags


def test_errors_is_not_set(
    scan: ScanFunc,
    result: dict[Path, _Result],
    errors: dict[Path, exceptions.ScannerError],
) -> None:
    scan(find("scanner/simple"))

    check_if_missing_plugin(result)

    assert not errors


def test_duration_is_set(scan: ScanFunc, result: dict[Path, _Result]) -> None:
    scan(find("scanner/simple"))

    check_if_missing_plugin(result)

    ogg = path_to_data_dir("scanner/simple/song1.ogg")
    mp3 = path_to_data_dir("scanner/simple/song1.mp3")
    assert result[mp3].duration == 4608
    assert result[ogg].duration == 4704


def test_seekable_is_set(scan: ScanFunc, result: dict[Path, _Result]) -> None:
    scan(find("scanner/simple"))

    check_if_missing_plugin(result)

    ogg = path_to_data_dir("scanner/simple/song1.ogg")
    assert result[ogg].seekable is True


def test_artist_is_set(scan: ScanFunc, result: dict[Path, _Result]) -> None:
    scan(find("scanner/simple"))

    check_if_missing_plugin(result)

    check(result, "scanner/simple/song1.mp3", "artist", ["name"])
    check(result, "scanner/simple/song1.ogg", "artist", ["name"])


def test_album_is_set(scan: ScanFunc, result: dict[Path, _Result]) -> None:
    scan(find("scanner/simple"))

    check_if_missing_plugin(result)

    check(result, "scanner/simple/song1.mp3", "album", ["albumname"])
    check(result, "scanner/simple/song1.ogg", "album", ["albumname"])


def test_track_is_set(scan: ScanFunc, result: dict[Path, _Result]) -> None:
    scan(find("scanner/simple"))

    check_if_missing_plugin(result)

    check(result, "scanner/simple/song1.mp3", "title", ["trackname"])
    check(result, "scanner/simple/song1.ogg", "title", ["trackname"])


def test_nonexistent_dir_does_not_fail(
    scan: ScanFunc, errors: dict[Path, exceptions.ScannerError]
) -> None:
    scan(find("scanner/does-not-exist"))
    assert not errors


def test_other_media_is_ignored(scan: ScanFunc, result: dict[Path, _Result]) -> None:
    scan(find("scanner/image"))
    assert not next(iter(result.values())).playable


def test_log_file_that_gst_thinks_is_mpeg_1_is_ignored(
    scan: ScanFunc, result: dict[Path, _Result]
) -> None:
    scan([path_to_data_dir("scanner/example.log")])

    check_if_missing_plugin(result)

    log = path_to_data_dir("scanner/example.log")
    assert result[log].duration is None


def test_empty_wav_file(scan: ScanFunc, result: dict[Path, _Result]) -> None:
    scan([path_to_data_dir("scanner/empty.wav")])
    wav = path_to_data_dir("scanner/empty.wav")
    assert result[wav].duration == 0


def test_uri_list(scan: ScanFunc, result: dict[Path, _Result]) -> None:
    path = path_to_data_dir("scanner/playlist.m3u")
    scan([path])
    assert result[path].mime == "text/uri-list"


def test_text_plain(
    scan: ScanFunc,
    result: dict[Path, _Result],
    errors: dict[Path, exceptions.ScannerError],
) -> None:
    # GStreamer either fails to typefind plain text at all, or, since
    # 1.28.5, types .txt as application/x-subtitle by extension.
    # Neither outcome is playable.
    path = path_to_data_dir("scanner/plain.txt")
    scan([path])
    assert path in errors or not result[path].playable


def test_scan_uses_the_default_timeout(mocker: MockerFixture) -> None:
    gst_read = mocker.patch("mopidy.audio.scan.GstRead")
    uri = path_to_uri(path_to_data_dir("scanner/simple/song1.ogg"))

    make_scanner(timeout=4321).scan(uri)

    assert gst_read.call_args.kwargs["timeout"] == 4321


def test_per_call_timeout_overrides_the_default(mocker: MockerFixture) -> None:
    gst_read = mocker.patch("mopidy.audio.scan.GstRead")
    uri = path_to_uri(path_to_data_dir("scanner/simple/song1.ogg"))

    make_scanner(timeout=4321).scan(uri, timeout=1234)

    assert gst_read.call_args.kwargs["timeout"] == 1234


def test_uri_scheme_without_a_source_element_gives_scanner_error() -> None:
    with pytest.raises(exceptions.ScannerError, match="nosuchscheme"):
        make_scanner().scan("nosuchscheme:foo")


@pytest.mark.skip(reason="Not implemented")
def test_song_without_time_is_handeled() -> None:
    pass
