import pathlib

import pytest

from mopidy._exts.file.media_dirs import MediaDir, MediaDirs
from mopidy.config import Config
from tests import path_to_data_dir


@pytest.mark.parametrize(
    "entry",
    [
        f"  {path_to_data_dir('')}  |  My Music  ",
        f"{path_to_data_dir('')} | My Music",
    ],
)
def test_whitespace_is_stripped(entry: str) -> None:
    media_dirs = MediaDirs(Config({"file": {"media_dirs": [entry]}}))

    assert list(media_dirs) == [MediaDir(path=path_to_data_dir(""), name="My Music")]


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("media/song.ogg", True),
        ("media/album/song.ogg", True),
        ("media/no-such-file.ogg", True),
        ("media/../secret.ogg", False),
        ("media/link.ogg", False),
        ("media-2/song.ogg", False),
        ("secret.ogg", False),
    ],
)
def test_contains(tmp_path: pathlib.Path, path: str, expected: bool) -> None:
    for name in ("media/song.ogg", "media/album/song.ogg", "media-2/song.ogg"):
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).touch()
    (tmp_path / "secret.ogg").touch()
    (tmp_path / "media/link.ogg").symlink_to(tmp_path / "secret.ogg")
    media_dirs = MediaDirs(Config({"file": {"media_dirs": [str(tmp_path / "media")]}}))

    assert media_dirs.contains(tmp_path / path) is expected


def test_contains_nothing_without_media_dirs(tmp_path: pathlib.Path) -> None:
    media_dirs = MediaDirs(Config({"file": {"media_dirs": []}}))

    assert media_dirs.contains(tmp_path) is False
