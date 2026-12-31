import logging
from typing import ClassVar, override

import pykka

from mopidy import backend
from mopidy.config import Config
from mopidy.media import MediaReader
from mopidy.types import DurationMs, Uri, UriScheme

from . import library
from .media_dirs import MediaDirs

logger = logging.getLogger(__name__)


class FileBackend(pykka.ThreadingActor, backend.Backend):
    uri_schemes: ClassVar[list[UriScheme]] = [UriScheme("file")]

    def __init__(self, *, config: Config) -> None:
        super().__init__(config=config)
        self._media_dirs = MediaDirs(config)
        self._media_reader = MediaReader.create(
            config=config,
            timeout=DurationMs(config["file"]["metadata_timeout"]),
        )
        self.library = library.FileLibraryProvider(
            backend=self,
            config=config,
            media_reader=self._media_reader,
        )
        self.playback = FilePlaybackProvider(backend=self)
        self.playlists = None

    @override
    def on_stop(self) -> None:
        self._media_reader.close()


class FilePlaybackProvider(backend.PlaybackProvider):
    backend: FileBackend

    @override
    def translate_uri(self, uri: Uri) -> Uri | None:
        target = self.backend._media_reader.find_playback_target(
            uri, is_uri_allowed=None
        )
        return target.uri if target else None
