import warnings
from collections.abc import Iterator
from typing import ClassVar, cast

import pykka
import pytest

from mopidy import backend
from mopidy.audio._api import AudioProxy
from mopidy.backend import BackendActor, BackendProxy
from mopidy.backend._start import start_backend_actor
from mopidy.config import Config
from mopidy.core import Core
from mopidy.models import Track
from mopidy.testing._audio import DummyAudio
from mopidy.types import PlaybackState, Uri, UriScheme


@pytest.fixture
def audio() -> Iterator[AudioProxy]:
    yield cast(AudioProxy, DummyAudio.start().proxy())
    pykka.ActorRegistry.stop_all()


def start_backend(
    backend_class: type[backend.Backend],
    *,
    config: Config,
    audio: AudioProxy,
) -> BackendProxy:
    return start_backend_actor(
        cast(type[BackendActor], backend_class),
        config=config,
        audio=audio,
    )


class ConfigOnlyBackend(pykka.ThreadingActor, backend.Backend):
    def __init__(self, *, config: Config) -> None:
        super().__init__(config=config)
        self.config = config


class AudioBackend(pykka.ThreadingActor, backend.Backend):
    def __init__(self, *, config: Config, audio: AudioProxy) -> None:
        super().__init__(config=config, audio=audio)
        self.audio = audio


class NoInitBackend(pykka.ThreadingActor, backend.Backend):
    pass


class BackendFirstNoInitBackend(backend.Backend, pykka.ThreadingActor):
    pass


@pytest.mark.parametrize(
    "backend_class", [ConfigOnlyBackend, NoInitBackend, BackendFirstNoInitBackend]
)
def test_backend_without_audio_argument_starts_with_no_warning(
    audio: AudioProxy, backend_class: type[backend.Backend]
) -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        proxy = start_backend(backend_class, config=Config({}), audio=audio)

    assert proxy.ping().get() is True


def test_backend_with_audio_argument_gets_audio_and_warns(audio: AudioProxy) -> None:
    with pytest.warns(DeprecationWarning, match="AudioBackend") as records:
        proxy = start_backend(AudioBackend, config=Config({}), audio=audio)

    assert proxy.audio.get() is audio
    assert "Mopidy 5.0" in str(records[0].message)


class PlayingBackend(backend.Backend, pykka.ThreadingActor):
    uri_schemes: ClassVar[list[UriScheme]] = [UriScheme("dummy")]

    def __init__(self, *, config: Config) -> None:
        super().__init__(config=config)
        self.library = TrackLibraryProvider(backend=self)
        self.playback = backend.PlaybackProvider(backend=self)


class TrackLibraryProvider(backend.LibraryProvider):
    def lookup(self, uri: Uri) -> list[Track]:
        return [Track(uri=uri, length=1234)]


def test_backend_without_audio_argument_plays_track(audio: AudioProxy) -> None:
    config = Config({"core": {"max_tracklist_length": 10000}})
    proxy = start_backend(PlayingBackend, config=config, audio=audio)
    core = Core(config=config, audio=audio, backends=[proxy])
    core.tracklist.add(uris=[Uri("dummy:a")])

    core.playback.play()

    assert audio.state.get() == PlaybackState.PLAYING
