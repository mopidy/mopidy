from __future__ import annotations

import contextlib
import locale
import logging
import operator
import os
import tempfile
from collections.abc import Generator
from pathlib import Path
from typing import IO, TYPE_CHECKING, Any, cast, override

from mopidy import backend
from mopidy._lib import paths
from mopidy.config import Config
from mopidy.exceptions import BackendError

from . import Extension, translator
from .types import M3UConfig

if TYPE_CHECKING:
    from mopidy.backend import Backend
    from mopidy.config import Config
    from mopidy.models import Playlist, Ref
    from mopidy.types import Uri

logger = logging.getLogger(__name__)


def log_environment_error(message: str, error: EnvironmentError) -> None:
    if isinstance(error.strerror, bytes):
        strerror = error.strerror.decode(locale.getpreferredencoding())
    else:
        strerror = error.strerror
    logger.error("%s: %s", message, strerror)


@contextlib.contextmanager
def replace(
    path: Path,
    mode: str = "w+b",
    encoding: str | None = None,
    errors: str | None = None,
) -> Generator[IO[Any]]:
    (fd, tempname) = tempfile.mkstemp(dir=str(path.parent))
    tempname = Path(tempname)
    try:
        fp = open(fd, mode, encoding=encoding, errors=errors)  # noqa: PTH123, SIM115
    except Exception:
        tempname.unlink()
        os.close(fd)
        raise
    try:
        yield fp
        fp.flush()
        os.fsync(fd)
        tempname.rename(path)
    except Exception:
        tempname.unlink()
        raise
    finally:
        fp.close()


class M3UPlaylistsProvider(backend.PlaylistsProvider):
    def __init__(self, backend: Backend, config: Config) -> None:
        super().__init__(backend)

        ext_config = cast(M3UConfig, config[Extension.ext_name])

        self._playlists_dir = (
            paths.expand_path(ext_config["playlists_dir"])
            if ext_config["playlists_dir"]
            else Extension.get_data_dir(config)
        )
        self._base_dir = (
            paths.expand_path(ext_config["base_dir"])
            if ext_config["base_dir"]
            else self._playlists_dir
        )
        self._default_encoding = ext_config["default_encoding"]
        self._default_extension = ext_config["default_extension"]

    @override
    def as_list(self) -> list[Ref]:
        result = []
        for entry in self._playlists_dir.iterdir():
            if entry.suffix not in [".m3u", ".m3u8"]:
                continue
            if not entry.is_file():
                continue
            playlist_path = entry.relative_to(self._playlists_dir)
            result.append(translator.path_to_ref(playlist_path))
        result.sort(key=operator.attrgetter("name"))
        return result

    @override
    def create(self, name: str) -> Playlist | None:
        path = translator.path_from_name(name.strip(), self._default_extension)
        try:
            with self._open(path, "w"):
                pass
            mtime = self._abspath(path).stat().st_mtime
        except OSError as e:
            log_environment_error(f"Error creating playlist {name!r}", e)
        else:
            return translator.playlist(path, [], mtime)

    @override
    def delete(self, uri: Uri) -> bool:
        path = translator.uri_to_path(uri)
        if not self._is_in_basedir(path):
            logger.debug("Ignoring path outside playlist dir: %s", uri)
            return False
        try:
            self._abspath(path).unlink()
        except OSError as e:
            log_environment_error(f"Error deleting playlist {uri!r}", e)
            return False
        else:
            return True

    @override
    def get_items(self, uri: Uri) -> list[Ref] | None:
        path = translator.uri_to_path(uri)
        if not self._is_in_basedir(path):
            logger.debug("Ignoring path outside playlist dir: %s", uri)
            return None
        try:
            items = self._load_items(path)
        except OSError as e:
            log_environment_error(f"Error reading playlist {uri!r}", e)
        else:
            return items

    @override
    def lookup(self, uri: Uri) -> Playlist | None:
        path = translator.uri_to_path(uri)
        if not self._is_in_basedir(path):
            logger.debug("Ignoring path outside playlist dir: %s", uri)
            return None
        try:
            items = self._load_items(path)
            mtime = self._abspath(path).stat().st_mtime
        except OSError as e:
            log_environment_error(f"Error reading playlist {uri!r}", e)
        else:
            return translator.playlist(path, items, mtime)

    @override
    def refresh(self) -> None:
        pass  # nothing to do

    @override
    def save(self, playlist: Playlist) -> Playlist | None:
        if playlist.uri is None:
            logger.debug("Playlist has no URI, cannot save")
            return None
        path = translator.uri_to_path(playlist.uri)
        if not self._is_in_basedir(path):
            logger.debug("Ignoring path outside playlist dir: %s", playlist.uri)
            return None
        name = translator.name_from_path(path)
        try:
            with self._open(path, "w") as fp:
                translator.dump_items(playlist.tracks, fp)
            if playlist.name and playlist.name != name:
                orig_path = path
                path = translator.path_from_name(playlist.name.strip())
                path = path.with_name(path.name + orig_path.suffix)
                self._abspath(orig_path).rename(self._abspath(path))
            mtime = self._abspath(path).stat().st_mtime
        except OSError as e:
            log_environment_error(f"Error saving playlist {playlist.uri!r}", e)
        else:
            return translator.playlist(path, playlist.tracks, mtime)

    def _abspath(self, path: Path) -> Path:
        if path.is_absolute():
            return path
        return self._playlists_dir / path

    def _is_in_basedir(self, local_path: Path) -> bool:
        local_path = self._abspath(local_path)
        return paths.is_path_inside_base_dir(local_path, self._playlists_dir)

    def _encoding(self, path: Path) -> str:
        return "utf-8" if path.suffix == ".m3u8" else self._default_encoding

    def _load_items(self, path: Path) -> list[Ref]:
        with self._open(path, "rb") as fp:
            data = fp.read()
        return translator.load_items(data, self._base_dir, self._encoding(path))

    def _open(
        self,
        path: Path,
        mode: str,
    ) -> contextlib._GeneratorContextManager[IO[Any]] | IO[Any]:
        if not path.is_absolute():
            path = self._abspath(path)
        if not self._is_in_basedir(path):
            msg = f"Path {path!r} is not inside playlist dir {self._playlists_dir!r}"
            raise BackendError(msg)
        if "w" in mode:
            return replace(path, mode, encoding=self._encoding(path), errors="replace")
        return path.open(mode)
