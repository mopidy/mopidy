from mopidy.types import PlaybackState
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
