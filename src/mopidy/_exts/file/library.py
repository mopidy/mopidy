from __future__ import annotations

import logging
from collections.abc import Generator
from typing import TYPE_CHECKING, cast, override

from mopidy import backend
from mopidy import config as config_lib
from mopidy._lib import paths
from mopidy.models import Ref, Track
from mopidy.types import Uri

from . import Extension
from .types import FileConfig

if TYPE_CHECKING:
    from mopidy.media import MediaReader

    from .backend import FileBackend

logger = logging.getLogger(__name__)


class FileLibraryProvider(backend.LibraryProvider):
    """Library for browsing local files."""

    # TODO: get_images that can pull from metadata and/or .folder.png etc?
    # TODO: handle playlists?

    backend: FileBackend

    def __init__(
        self,
        backend: FileBackend,
        config: config_lib.Config,
        media_reader: MediaReader,
    ) -> None:
        super().__init__(backend)

        ext_config = cast(FileConfig, config[Extension.ext_name])

        self._show_dotfiles = ext_config["show_dotfiles"]
        self._excluded_file_extensions = tuple(
            file_ext.lower() for file_ext in ext_config["excluded_file_extensions"]
        )
        self._follow_symlinks = ext_config["follow_symlinks"]

        self._media_reader = media_reader

        self._skip_metadata = ext_config["skip_metadata"]

        self.root_directory = self._get_root_directory()

    @override
    def browse(self, uri: Uri) -> list[Ref]:  # noqa: C901
        logger.debug("Browsing files at: %s", uri)
        result = []
        local_path = paths.uri_to_path(uri)

        if str(local_path) == "root":
            return list(self._get_media_dirs_refs())

        if not self.backend._media_dirs.contains(local_path):
            logger.warning(
                "Rejected attempt to browse path (%s) outside dirs defined "
                "in file/media_dirs config.",
                uri,
            )
            return []
        if paths.uri_to_path(uri).is_file():
            logger.error("Rejected attempt to browse file (%s)", uri)
            return []

        for dir_entry in local_path.iterdir():
            child_path = dir_entry.resolve()
            uri = paths.path_to_uri(child_path)

            if not self._show_dotfiles and dir_entry.name.startswith("."):
                continue

            if (
                self._excluded_file_extensions
                and dir_entry.suffix.lower() in self._excluded_file_extensions
            ):
                continue

            if dir_entry.is_symlink() and not self._follow_symlinks:
                logger.debug("Ignoring symlink: %s", uri)
                continue

            if not self.backend._media_dirs.contains(child_path):
                logger.debug("Ignoring symlink to outside base dir: %s", uri)
                continue

            if child_path.is_dir():
                result.append(Ref.directory(name=dir_entry.name, uri=uri))
            elif child_path.is_file():
                result.append(Ref.track(name=dir_entry.name, uri=uri))

        def order(ref: Ref) -> tuple:
            return (ref.type != Ref.DIRECTORY, ref.name)

        result.sort(key=order)

        return result

    @override
    def lookup(self, uri: Uri) -> list[Track]:
        logger.debug("Looking up file URI: %s", uri)
        local_path = paths.uri_to_path(uri)

        if not self.backend._media_dirs.contains(local_path):
            logger.warning(
                "Rejected attempt to look up path (%s) outside dirs defined "
                "in file/media_dirs config.",
                uri,
            )
            return []

        track = Track(uri=uri)
        if not self._skip_metadata:
            target = self._media_reader.find_playback_target(
                uri, is_uri_allowed=self.backend._is_uri_allowed
            )
            if target and target.info:
                track = target.info.track.replace(uri=uri)
            else:
                logger.warning("Failed looking up %s", uri)

        if not track.name:
            track = track.replace(
                name=local_path.name,
            )

        return [track]

    def _get_root_directory(self) -> Ref | None:
        media_dirs = list(self.backend._media_dirs)
        if not media_dirs:
            return None
        if len(media_dirs) == 1:
            uri = paths.path_to_uri(media_dirs[0].path)
        else:
            uri = Uri("file:root")
        return Ref.directory(name="Files", uri=uri)

    def _get_media_dirs_refs(self) -> Generator[Ref]:
        for media_dir in self.backend._media_dirs:
            yield Ref.directory(
                name=media_dir.name,
                uri=paths.path_to_uri(media_dir.path),
            )
