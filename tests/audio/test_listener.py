from unittest import mock

import pytest

from mopidy.audio._listener import AudioListener
from mopidy.types import DurationMs, PlaybackState, Uri


@pytest.fixture
def listener() -> AudioListener:
    return AudioListener()


def test_on_event_forwards_to_specific_handler(listener: AudioListener) -> None:
    listener.state_changed = mock.Mock()

    listener.on_event(
        "state_changed",
        old_state="stopped",
        new_state="playing",
        target_state=None,
    )

    listener.state_changed.assert_called_with(
        old_state="stopped",
        new_state="playing",
        target_state=None,
    )


def test_listener_has_default_impl_for_reached_end_of_stream(
    listener: AudioListener,
) -> None:
    listener.reached_end_of_stream()


def test_listener_has_default_impl_for_state_changed(listener: AudioListener) -> None:
    listener.state_changed(
        old_state=PlaybackState.STOPPED,
        new_state=PlaybackState.PLAYING,
        target_state=None,
    )


def test_listener_has_default_impl_for_stream_changed(listener: AudioListener) -> None:
    listener.stream_changed(Uri("dummy:a"))


def test_listener_has_default_impl_for_position_changed(
    listener: AudioListener,
) -> None:
    listener.position_changed(DurationMs(0))


def test_listener_has_default_impl_for_tags_changed(listener: AudioListener) -> None:
    listener.tags_changed(set())
