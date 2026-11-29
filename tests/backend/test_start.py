import warnings

import pykka
import pytest

from mopidy import backend
from mopidy.backend._start import start_backend_actor
from tests import dummy_audio


@pytest.fixture
def audio():
    proxy = dummy_audio.create_proxy()
    yield proxy
    pykka.ActorRegistry.stop_all()


class ConfigOnlyBackend(pykka.ThreadingActor, backend.Backend):
    def __init__(self, *, config):
        super().__init__(config=config)
        self.config = config


class AudioBackend(pykka.ThreadingActor, backend.Backend):
    def __init__(self, *, config, audio):
        super().__init__(config=config, audio=audio)
        self.audio = audio


class NoInitBackend(pykka.ThreadingActor, backend.Backend):
    pass


class BackendFirstNoInitBackend(backend.Backend, pykka.ThreadingActor):
    pass


@pytest.mark.parametrize(
    "backend_class", [ConfigOnlyBackend, NoInitBackend, BackendFirstNoInitBackend]
)
def test_backend_without_audio_argument_starts_with_no_warning(audio, backend_class):
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        proxy = start_backend_actor(backend_class, config={}, audio=audio)

    assert proxy.ping().get() is True


def test_backend_with_audio_argument_gets_audio_and_warns(audio):
    with pytest.warns(DeprecationWarning, match="AudioBackend") as records:
        proxy = start_backend_actor(AudioBackend, config={}, audio=audio)

    assert proxy.audio.get() is audio
    assert "Mopidy 5.0" in str(records[0].message)
