from unittest import mock

import pytest

from mopidy.core import CoreListener
from mopidy.models import TlTrack
from mopidy.types import DurationMs, Percentage, PlaybackState, TracklistId, Uri
from tests.factories import PlaylistFactory, TrackFactory


@pytest.fixture
def listener() -> CoreListener:
    return CoreListener()


@pytest.fixture
def tl_track() -> TlTrack:
    return TlTrack(tlid=TracklistId(1), track=TrackFactory.build())


def test_on_event_forwards_to_specific_handler(
    listener: CoreListener, tl_track: TlTrack
) -> None:
    listener.track_playback_paused = mock.Mock()

    listener.on_event("track_playback_paused", track=tl_track, position=DurationMs(0))

    listener.track_playback_paused.assert_called_with(
        track=tl_track,
        position=0,
    )


def test_listener_has_default_impl_for_track_playback_paused(
    listener: CoreListener, tl_track: TlTrack
) -> None:
    listener.track_playback_paused(tl_track, DurationMs(0))


def test_listener_has_default_impl_for_track_playback_resumed(
    listener: CoreListener, tl_track: TlTrack
) -> None:
    listener.track_playback_resumed(tl_track, DurationMs(0))


def test_listener_has_default_impl_for_track_playback_started(
    listener: CoreListener, tl_track: TlTrack
) -> None:
    listener.track_playback_started(tl_track)


def test_listener_has_default_impl_for_track_playback_ended(
    listener: CoreListener, tl_track: TlTrack
) -> None:
    listener.track_playback_ended(tl_track, DurationMs(0))


def test_listener_has_default_impl_for_playback_state_changed(
    listener: CoreListener,
) -> None:
    listener.playback_state_changed(
        PlaybackState.STOPPED,
        PlaybackState.PLAYING,
    )


def test_listener_has_default_impl_for_tracklist_changed(
    listener: CoreListener,
) -> None:
    listener.tracklist_changed()


def test_listener_has_default_impl_for_playlists_loaded(listener: CoreListener) -> None:
    listener.playlists_loaded()


def test_listener_has_default_impl_for_playlist_changed(listener: CoreListener) -> None:
    listener.playlist_changed(PlaylistFactory.build())


def test_listener_has_default_impl_for_playlist_deleted(listener: CoreListener) -> None:
    listener.playlist_deleted(Uri("dummy:playlist"))


def test_listener_has_default_impl_for_options_changed(listener: CoreListener) -> None:
    listener.options_changed()


def test_listener_has_default_impl_for_volume_changed(listener: CoreListener) -> None:
    listener.volume_changed(Percentage(70))


def test_listener_has_default_impl_for_mute_changed(listener: CoreListener) -> None:
    listener.mute_changed(True)


def test_listener_has_default_impl_for_seeked(listener: CoreListener) -> None:
    listener.seeked(DurationMs(0))


def test_listener_has_default_impl_for_stream_title_changed(
    listener: CoreListener,
) -> None:
    listener.stream_title_changed("foobar")
