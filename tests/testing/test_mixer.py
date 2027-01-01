import pykka

from mopidy.testing import DummyServer
from mopidy.types import Percentage
from tests.testing import CoreEventRecorder


def test_mixer_volume_and_mute_start_as_unknown(server: DummyServer) -> None:
    assert server.core.mixer.get_volume().get() is None
    assert server.core.mixer.get_mute().get() is None


def test_mixer_changes_give_core_events(
    server: DummyServer, recorder: pykka.ActorProxy[CoreEventRecorder]
) -> None:
    server.mixer.set_volume(Percentage(30)).get()
    server.mixer.set_mute(True).get()
    server.wait_for_core()

    assert server.core.mixer.get_volume().get() == 30
    assert server.core.mixer.get_mute().get() is True
    assert recorder.get_event_names().get() == ["volume_changed", "mute_changed"]
