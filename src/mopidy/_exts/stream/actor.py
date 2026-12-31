import fnmatch
import logging
import re
import urllib.parse
from typing import override

import pykka

from mopidy import backend
from mopidy.audio._utils import supported_uri_schemes
from mopidy.config import Config
from mopidy.media import MediaReader
from mopidy.models import Track
from mopidy.types import DurationMs, Uri, UriScheme

logger = logging.getLogger(__name__)


class StreamBackend(pykka.ThreadingActor, backend.Backend):
    def __init__(self, *, config: Config) -> None:
        super().__init__(config=config)

        self._media_reader = MediaReader.create(
            config=config,
            timeout=DurationMs(config["stream"]["timeout"]),
        )

        blacklist = config["stream"]["metadata_blacklist"]
        self._blacklist_re = re.compile(
            rf"^({'|'.join(fnmatch.translate(u) for u in blacklist)})$",
        )

        self.library = StreamLibraryProvider(backend=self)
        self.playback = StreamPlaybackProvider(backend=self)
        self.playlists = None

        uri_schemes = supported_uri_schemes(config["stream"]["protocols"])
        if UriScheme("file") in StreamBackend.uri_schemes and config["file"]["enabled"]:
            logger.warning(
                'The stream/protocols config value includes the "file" '
                'protocol. "file" playback is now handled by Mopidy-File. '
                "Please remove it from the stream/protocols config.",
            )
            uri_schemes -= {UriScheme("file")}
        StreamBackend.uri_schemes = sorted(uri_schemes)

    @override
    def on_stop(self) -> None:
        self._media_reader.close()

    def _is_uri_allowed(self, uri: Uri) -> bool:
        return urllib.parse.urlsplit(uri).scheme in self.uri_schemes


class StreamLibraryProvider(backend.LibraryProvider):
    backend: StreamBackend

    @override
    def lookup(self, uri: Uri) -> list[Track]:
        if not self.backend._is_uri_allowed(uri):
            return []

        if self.backend._blacklist_re.match(uri):
            logger.debug("URI matched metadata lookup blacklist: %s", uri)
            return [Track(uri=uri)]

        target = self.backend._media_reader.find_playback_target(
            uri, is_uri_allowed=self.backend._is_uri_allowed
        )

        if target and target.info:
            track = target.info.track.replace(uri=uri)
        else:
            logger.warning("Problem looking up %s", uri)
            track = Track(uri=uri)

        return [track]


class StreamPlaybackProvider(backend.PlaybackProvider):
    backend: StreamBackend

    _live_uri: Uri | None = None

    @override
    def translate_uri(self, uri: Uri) -> Uri | None:
        self._live_uri = None

        if not self.backend._is_uri_allowed(uri):
            return None

        if self.backend._blacklist_re.match(uri):
            logger.debug("URI matched metadata lookup blacklist: %s", uri)
            return uri

        target = self.backend._media_reader.find_playback_target(
            uri, is_uri_allowed=self.backend._is_uri_allowed
        )
        if target is None:
            return None

        # A radio stream cannot seek and has no duration.
        info = target.info
        if (
            info is not None
            and info.playable
            and not info.seekable
            and info.track.length is None
        ):
            self._live_uri = target.uri

        return target.uri

    @override
    def is_live(self, uri: Uri) -> bool:
        return uri == self._live_uri
