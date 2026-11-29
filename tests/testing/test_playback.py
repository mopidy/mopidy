from typing import ClassVar

import pytest

from mopidy import backend
from mopidy.models import Track
from mopidy.testing import DummyBackend, DummyServer
from mopidy.types import PlaybackState, Uri, UriScheme
from tests.testing import TRACK_A, TRACK_B, play


def test_end_stream_plays_the_next_track(server):
    play(server, TRACK_A, TRACK_B)
    assert server.core.playback.get_current_track().get() == TRACK_A

    server.playback.end_stream()

    assert server.core.playback.get_current_track().get() == TRACK_B
    assert server.core.playback.get_state().get() == PlaybackState.PLAYING


def test_end_stream_of_the_last_track_stops_playback(server, recorder):
    play(server, TRACK_A)

    server.playback.end_stream()
    server.wait_for_core()

    assert server.core.playback.get_current_track().get() is None
    assert server.core.playback.get_state().get() == PlaybackState.STOPPED
    assert "track_playback_ended" in recorder.get_event_names().get()


def test_fail_track_makes_core_skip_to_the_next_track(server, recorder):
    server.playback.fail_track(uri=TRACK_A.uri)

    play(server, TRACK_A, TRACK_B)

    assert server.core.playback.get_current_track().get() == TRACK_B
    assert server.core.playback.get_state().get() == PlaybackState.PLAYING
    assert recorder.get_event_names().get() == [
        "tracklist_changed",
        "playback_state_changed",
        "track_playback_started",
    ]


def test_fail_track_lets_the_stream_that_plays_pause_and_resume(server):
    play(server, TRACK_A, TRACK_B)
    server.playback.fail_track(uri=TRACK_A.uri)

    server.core.playback.pause().get()

    assert server.core.playback.get_state().get() == PlaybackState.PAUSED

    server.core.playback.resume().get()

    assert server.core.playback.get_current_track().get() == TRACK_A
    assert server.core.playback.get_state().get() == PlaybackState.PLAYING


def test_fail_track_makes_a_later_play_of_the_stream_that_plays_fail(server):
    play(server, TRACK_A, TRACK_B)
    server.playback.fail_track(uri=TRACK_A.uri)

    tl_track_a = server.core.tracklist.get_tl_tracks().get()[0]
    server.core.playback.play(tlid=tl_track_a.tlid).get()

    assert server.core.playback.get_current_track().get() == TRACK_B


class TranslatingPlaybackProvider(backend.PlaybackProvider):
    def translate_uri(self, uri):
        if uri.endswith(":none"):
            return None
        return Uri(f"file:///music/{uri.split(':')[-1]}.mp3")


class TranslatingBackend(DummyBackend):
    uri_schemes: ClassVar[list[UriScheme]] = [UriScheme("translating")]

    def __init__(self, config):
        super().__init__(config)
        self.playback = TranslatingPlaybackProvider(backend=self)


TRANSLATING_A = Track(uri="translating:a", length=40000)
TRANSLATING_B = Track(uri="translating:b", length=40000)
TRANSLATING_NONE = Track(uri="translating:none", length=40000)


def test_fail_track_with_a_backend_that_translates_uris():
    with DummyServer(backend=TranslatingBackend) as server:
        server.playback.fail_track(uri=TRANSLATING_A.uri)

        play(server, TRANSLATING_A, TRANSLATING_B)

        assert server.core.playback.get_current_track().get() == TRANSLATING_B


def test_fail_track_with_no_playback_target_does_nothing():
    with DummyServer(backend=TranslatingBackend) as server:
        server.playback.fail_track(uri=TRANSLATING_NONE.uri)

        play(server, TRANSLATING_NONE, TRANSLATING_B)

        assert server.core.playback.get_current_track().get() == TRANSLATING_B


def test_fail_track_with_an_unknown_uri_scheme_raises(server):
    with pytest.raises(ValueError, match=r"'unknown:a'.*\['dummy'\]"):
        server.playback.fail_track(uri=Uri("unknown:a"))


def test_end_stream_into_a_failed_track_stops_playback(server, recorder):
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
