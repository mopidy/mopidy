import warnings
from typing import ClassVar

import pykka
import pytest

from mopidy import backend
from mopidy.backend._start import start_backend_actor
from mopidy.core import Core
from mopidy.models import Track
from mopidy.testing._audio import DummyAudio
from mopidy.types import PlaybackState, UriScheme


@pytest.fixture
def audio():
    proxy = DummyAudio.start().proxy()
    yield proxy
    pykka.ActorRegistry.stop_all()


class ConfigOnlyBackend(pykka.ThreadingActor, backend.Backend):
    def __init__(self, *, config) -> None:
        super().__init__(config=config)
        self.config = config


class AudioBackend(pykka.ThreadingActor, backend.Backend):
    def __init__(self, *, config, audio) -> None:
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
    audio, backend_class
) -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        proxy = start_backend_actor(backend_class, config={}, audio=audio)

    assert proxy.ping().get() is True


def test_backend_with_audio_argument_gets_audio_and_warns(audio) -> None:
    with pytest.warns(DeprecationWarning, match="AudioBackend") as records:
        proxy = start_backend_actor(AudioBackend, config={}, audio=audio)

    assert proxy.audio.get() is audio
    assert "Mopidy 5.0" in str(records[0].message)


class PlayingBackend(backend.Backend, pykka.ThreadingActor):
    uri_schemes: ClassVar[list[UriScheme]] = [UriScheme("dummy")]

    def __init__(self, *, config) -> None:
        super().__init__(config=config)
        self.library = TrackLibraryProvider(backend=self)
        self.playback = backend.PlaybackProvider(backend=self)


class TrackLibraryProvider(backend.LibraryProvider):
    def lookup(self, uri):
        return [Track(uri=uri, length=1234)]


def test_backend_without_audio_argument_plays_track(audio) -> None:
    config = {"core": {"max_tracklist_length": 10000}}
    proxy = start_backend_actor(PlayingBackend, config=config, audio=audio)
    core = Core(config=config, audio=audio, backends=[proxy])
    core.tracklist.add(uris=["dummy:a"])

    core.playback.play()

    assert audio.state.get() == PlaybackState.PLAYING
