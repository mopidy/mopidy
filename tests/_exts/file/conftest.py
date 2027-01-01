import pytest

from mopidy._exts.file import backend
from mopidy.backend import LibraryProvider
from mopidy.config import Config
from tests import path_to_data_dir


@pytest.fixture
def media_dirs() -> list[str]:
    return [str(path_to_data_dir(""))]


@pytest.fixture
def follow_symlinks() -> bool:
    return False


@pytest.fixture
def read_metadata() -> bool:
    return True


@pytest.fixture
def metadata_timeout() -> int:
    return 1000


@pytest.fixture
def stream_protocols() -> list[str] | None:
    return ["http"]


@pytest.fixture
def config(
    media_dirs: list[str],
    follow_symlinks: bool,
    read_metadata: bool,
    metadata_timeout: int,
    stream_protocols: list[str] | None,
) -> Config:
    return Config(
        {
            "proxy": {},
            "file": {
                "show_dotfiles": False,
                "media_dirs": media_dirs,
                "excluded_file_extensions": [".conf"],
                "follow_symlinks": follow_symlinks,
                "read_metadata": read_metadata,
                "metadata_timeout": metadata_timeout,
            },
            "stream": {"protocols": stream_protocols},
        }
    )


@pytest.fixture
def provider(config: Config) -> LibraryProvider:
    library = backend.FileBackend(config=config).library
    assert library
    return library
