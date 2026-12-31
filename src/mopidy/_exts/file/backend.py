import logging
import urllib.parse
from typing import ClassVar, override

import pykka

from mopidy import backend
from mopidy._lib import paths
from mopidy.config import Config
from mopidy.media import MediaReader, MediaReaderError
from mopidy.types import DurationMs, Uri, UriScheme

from . import library
from .media_dirs import MediaDirs

logger = logging.getLogger(__name__)


class FileBackend(pykka.ThreadingActor, backend.Backend):
    uri_schemes: ClassVar[list[UriScheme]] = [UriScheme("file")]

    def __init__(self, *, config: Config) -> None:
        super().__init__(config=config)
        self._media_dirs = MediaDirs(config)
        # The value is None if it is not valid.
        self._stream_uri_schemes = config["stream"]["protocols"] or ()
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

    def _is_uri_allowed(self, uri: Uri) -> bool:
        scheme = urllib.parse.urlsplit(uri).scheme
        if scheme == "file":
            return self._media_dirs.contains(paths.uri_to_path(uri))
        return scheme in self._stream_uri_schemes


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

        # Only a playlist document needs a search for something that plays. The
        # metadata of other files is not used here, and can be slow to read.
        try:
            entries = self.backend._media_reader.read_playlist_entries(uri)
        except MediaReaderError as exc:
            logger.warning("Cannot play %s: %s", uri, exc)
            return None
        if not entries:
            return uri

        target = self.backend._media_reader.find_playback_target(
            uri, is_uri_allowed=self.backend._is_uri_allowed
        )
        return target.uri if target else None
