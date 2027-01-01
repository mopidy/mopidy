from pathlib import Path

import pytest

from mopidy._lib import paths
from mopidy.backend import LibraryProvider
from mopidy.types import Uri
from tests import path_to_data_dir


@pytest.mark.parametrize("follow_symlinks", [True, False])
@pytest.mark.parametrize(
    ("uri", "expected_error"),
    [
        (
            "file:root",
            None,
        ),
        (
            "not_in_data_path",
            "Rejected attempt to browse path",
        ),
        (
            paths.path_to_uri(path_to_data_dir("song1.wav")),
            "Rejected attempt to browse file",
        ),
        (
            paths.path_to_uri(path_to_data_dir("")),
            None,
        ),
    ],
)
def test_file_browse(
    provider: LibraryProvider,
    uri: Uri,
    expected_error: str | None,
    caplog: pytest.LogCaptureFixture,
) -> None:
    result = provider.browse(uri)

    assert isinstance(result, list)
    if expected_error:
        assert len(result) == 0
        assert expected_error in caplog.text
    else:
        assert len(result) >= 1


@pytest.mark.parametrize(
    ("media_dirs", "expected"),
    [
        ([str(path_to_data_dir(""))], False),
        ([str(path_to_data_dir("")), str(path_to_data_dir(""))], True),
        ([], None),
        ([str(path_to_data_dir("song1.wav"))], None),
        (["|" + str(path_to_data_dir(""))], False),
    ],
)
def test_file_root_directory(provider: LibraryProvider, expected: bool | None) -> None:
    ref = provider.root_directory
    if expected is None:
        assert not ref
        return
    assert ref is not None
    assert ref.name == "Files"
    assert (ref.uri == "file:root") == expected


class TestSymlinks:
    @pytest.fixture
    def media_dirs(self, tmp_path: Path) -> list[str]:
        media_dir = tmp_path / "media"
        media_dir.mkdir()
        (media_dir / "song.ogg").touch()
        (media_dir / "inside.ogg").symlink_to(media_dir / "song.ogg")
        (tmp_path / "secret.ogg").touch()
        (media_dir / "outside.ogg").symlink_to(tmp_path / "secret.ogg")
        return [str(media_dir)]

    @pytest.mark.parametrize(
        ("follow_symlinks", "expected"),
        [
            (True, ["inside.ogg", "song.ogg"]),
            (False, ["song.ogg"]),
        ],
    )
    def test_browse_hides_symlinks_to_outside_media_dirs(
        self, provider: LibraryProvider, tmp_path: Path, expected: list[str]
    ) -> None:
        result = provider.browse(paths.path_to_uri(tmp_path / "media"))

        assert [ref.name for ref in result] == expected
