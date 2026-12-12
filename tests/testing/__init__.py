from typing import Any

import pykka

from mopidy.core import CoreListener
from mopidy.models import Track
from mopidy.testing import DummyServer

TRACK_A = Track(uri="dummy:a", length=40000)
TRACK_B = Track(uri="dummy:b", length=40000)


class CoreEventRecorder(pykka.ThreadingActor, CoreListener):
    def __init__(self) -> None:
        super().__init__()
        self.events: list[tuple[str, dict[str, Any]]] = []

    def on_event(self, event: Any, **kwargs: Any) -> None:
        self.events.append((event, kwargs))

    def get_event_names(self) -> list[str]:
        return [name for name, _ in self.events]


def play(server: DummyServer, *tracks: Track) -> None:
    server.backend.add_tracks(*tracks).get()
    server.core.tracklist.add(uris=[track.uri for track in tracks]).get()
    server.core.playback.play().get()
    server.wait_for_core()
