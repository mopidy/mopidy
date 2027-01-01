import threading
from typing import ClassVar

import pykka
import pytest

from mopidy import backend
from mopidy.config import Config
from mopidy.models import Track
from mopidy.testing import DummyBackend, DummyBackendProxy, DummyServer
from mopidy.types import PlaybackState, Uri, UriScheme
from tests.testing import TRACK_A, TRACK_B, CoreEventRecorder, play


def test_end_stream_plays_the_next_track(server: DummyServer) -> None:
    play(server, TRACK_A, TRACK_B)
    assert server.core.playback.get_current_track().get() == TRACK_A

    server.playback.end_stream()

    assert server.core.playback.get_current_track().get() == TRACK_B
    assert server.core.playback.get_state().get() == PlaybackState.PLAYING


def test_end_stream_of_the_last_track_stops_playback(
    server: DummyServer, recorder: pykka.ActorProxy[CoreEventRecorder]
) -> None:
    play(server, TRACK_A)

    server.playback.end_stream()
    server.wait_for_core()

    assert server.core.playback.get_current_track().get() is None
    assert server.core.playback.get_state().get() == PlaybackState.STOPPED
    assert "track_playback_ended" in recorder.get_event_names().get()


def test_fail_track_makes_core_skip_to_the_next_track(
    server: DummyServer, recorder: pykka.ActorProxy[CoreEventRecorder]
) -> None:
    server.playback.fail_track(uri=TRACK_A.uri)

    play(server, TRACK_A, TRACK_B)

    assert server.core.playback.get_current_track().get() == TRACK_B
    assert server.core.playback.get_state().get() == PlaybackState.PLAYING
    assert recorder.get_event_names().get() == [
        "tracklist_changed",
        "playback_state_changed",
        "track_playback_started",
    ]


def test_fail_track_lets_the_stream_that_plays_pause_and_resume(
    server: DummyServer,
) -> None:
    play(server, TRACK_A, TRACK_B)
    server.playback.fail_track(uri=TRACK_A.uri)

    server.core.playback.pause().get()

    assert server.core.playback.get_state().get() == PlaybackState.PAUSED

    server.core.playback.resume().get()

    assert server.core.playback.get_current_track().get() == TRACK_A
    assert server.core.playback.get_state().get() == PlaybackState.PLAYING


def test_fail_track_makes_a_later_play_of_the_stream_that_plays_fail(
    server: DummyServer,
) -> None:
    play(server, TRACK_A, TRACK_B)
    server.playback.fail_track(uri=TRACK_A.uri)

    tl_track_a = server.core.tracklist.get_tl_tracks().get()[0]
    server.core.playback.play(tlid=tl_track_a.tlid).get()

    assert server.core.playback.get_current_track().get() == TRACK_B


class TranslatingPlaybackProvider(backend.PlaybackProvider):
    def translate_uri(self, uri: Uri) -> Uri | None:
        if uri.endswith(":none"):
            return None
        return Uri(f"file:///music/{uri.split(':')[-1]}.mp3")


class TranslatingBackend(DummyBackend):
    uri_schemes: ClassVar[list[UriScheme]] = [UriScheme("translating")]

    def __init__(self, config: Config) -> None:
        super().__init__(config)
        self.playback = TranslatingPlaybackProvider(backend=self)


TRANSLATING_A = Track(uri="translating:a", length=40000)
TRANSLATING_B = Track(uri="translating:b", length=40000)
TRANSLATING_NONE = Track(uri="translating:none", length=40000)


def test_fail_track_with_a_backend_that_translates_uris() -> None:
    with DummyServer[DummyBackendProxy](backend=TranslatingBackend) as server:
        server.playback.fail_track(uri=TRANSLATING_A.uri)

        play(server, TRANSLATING_A, TRANSLATING_B)

        assert server.core.playback.get_current_track().get() == TRANSLATING_B


def test_fail_track_with_no_playback_target_does_nothing() -> None:
    with DummyServer[DummyBackendProxy](backend=TranslatingBackend) as server:
        server.playback.fail_track(uri=TRANSLATING_NONE.uri)

        play(server, TRANSLATING_NONE, TRANSLATING_B)

        assert server.core.playback.get_current_track().get() == TRANSLATING_B


def test_fail_track_with_an_unknown_uri_scheme_raises(server: DummyServer) -> None:
    with pytest.raises(ValueError, match=r"'unknown:a'.*\['dummy'\]"):
        server.playback.fail_track(uri=Uri("unknown:a"))


def test_end_stream_into_a_failed_track_stops_playback(
    server: DummyServer, recorder: pykka.ActorProxy[CoreEventRecorder]
) -> None:
    play(server, TRACK_A, TRACK_B)
    server.playback.fail_track(uri=TRACK_B.uri)

    server.playback.end_stream()
    server.wait_for_core()

    assert server.core.playback.get_current_track().get() is None
    assert server.core.playback.get_state().get() == PlaybackState.STOPPED
    assert recorder.get_event_names().get()[-2:] == [
        "playback_state_changed",
        "track_playback_ended",
    ]


def test_set_stream_metadata_sets_the_stream_title(
    server: DummyServer, recorder: pykka.ActorProxy[CoreEventRecorder]
) -> None:
    play(server, TRACK_A)

    server.playback.set_stream_metadata(title="Song")
    server.wait_for_core()

    assert server.core.playback.get_stream_title().get() == "Song"
    assert recorder.get_event_names().get()[-1] == "stream_title_changed"


def test_set_stream_metadata_with_no_title_clears_the_stream_title(
    server: DummyServer,
) -> None:
    play(server, TRACK_A)
    server.playback.set_stream_metadata(title="Song")

    server.playback.set_stream_metadata()

    assert server.core.playback.get_stream_title().get() is None


def test_set_stream_metadata_acts_after_earlier_calls_to_core() -> None:
    # Core waits for the backend in play(), and the backend waits for the
    # gate. Thus play() stays in the inbox of core until the gate opens.
    gate = threading.Event()

    class GatedPlaybackProvider(backend.PlaybackProvider):
        def translate_uri(self, uri: Uri) -> Uri | None:
            gate.wait(timeout=5)
            return uri

    class GatedBackend(DummyBackend):
        def __init__(self, config: Config) -> None:
            super().__init__(config)
            self.playback = GatedPlaybackProvider(backend=self)

    with DummyServer(backend=GatedBackend) as server:
        server.backend.add_tracks(TRACK_A).get()
        server.core.tracklist.add(uris=[TRACK_A.uri]).get()
        server.core.playback.play()

        trigger = threading.Thread(
            target=server.playback.set_stream_metadata,
            kwargs={"title": "Song"},
        )
        trigger.start()
        trigger.join(timeout=0.1)
        gate.set()
        trigger.join()

        assert server.core.playback.get_stream_title().get() == "Song"
