import logging
from typing import ClassVar, override

import pykka

from mopidy import backend
from mopidy._lib import paths
from mopidy.audio import AudioProxy
from mopidy.config import Config
from mopidy.types import Uri, UriScheme

from . import library
from .media_dirs import MediaDirs

logger = logging.getLogger(__name__)


class FileBackend(pykka.ThreadingActor, backend.Backend):
    uri_schemes: ClassVar[list[UriScheme]] = [UriScheme("file")]

    @override
    def __init__(self, *, config: Config, audio: AudioProxy) -> None:
        super().__init__(config=config, audio=audio)
        self._media_dirs = MediaDirs(config)
        self.library = library.FileLibraryProvider(backend=self, config=config)
        self.playback = FilePlaybackProvider(audio=audio, backend=self)
        self.playlists = None


class FilePlaybackProvider(backend.PlaybackProvider):
    backend: FileBackend

    @override
    def translate_uri(self, uri: Uri) -> Uri | None:
        # lookup() has the same check, but tracks can be played without a lookup.
        if not self.backend._media_dirs.contains(paths.uri_to_path(uri)):
            logger.warning(
                "Rejected attempt to play path (%s) outside dirs defined "
                "in file/media_dirs config.",
                uri,
            )
            return None
        return uri
