import dataclasses
import logging
import os
import pathlib
from collections.abc import Generator, Iterator

from mopidy._lib import paths
from mopidy.config import Config

logger = logging.getLogger(__name__)


@dataclasses.dataclass(frozen=True)
class MediaDir:
    path: pathlib.Path
    name: str


class MediaDirs:
    """The directories in the `file/media_dirs` config."""

    def __init__(self, config: Config) -> None:
        self._media_dirs = list(self._get_media_dirs(config))

    def __iter__(self) -> Iterator[MediaDir]:
        return iter(self._media_dirs)

    def contains(self, path: pathlib.Path) -> bool:
        """Check if the path is inside one of the media directories."""
        return any(
            paths.is_path_inside_base_dir(path, media_dir.path)
            for media_dir in self._media_dirs
        )

    def _get_media_dirs(self, config: Config) -> Generator[MediaDir]:
        for entry in config["file"]["media_dirs"]:
            media_dir_split = [part.strip() for part in entry.split("|", 1)]
            local_path = paths.expand_path(media_dir_split[0])

            if local_path is None:
                logger.debug(
                    "Failed expanding path (%s) from file/media_dirs config value.",
                    media_dir_split[0],
                )
                continue
            elif not local_path.is_dir():
                logger.warning(
                    "%s is not a directory. Please create the directory or "
                    "update the file/media_dirs config value.",
                    local_path.as_uri(),
                )
                continue

            if len(media_dir_split) == 2:
                name = media_dir_split[1]
            else:
                # TODO: MPD client should accept `/` in dir name
                name = media_dir_split[0].replace(os.sep, "+")

            yield MediaDir(path=local_path, name=name)
