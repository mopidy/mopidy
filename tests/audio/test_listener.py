from unittest import mock

import pytest

from mopidy.audio._listener import AudioListener


@pytest.fixture
def listener():
    return AudioListener()


def test_on_event_forwards_to_specific_handler(listener) -> None:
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


def test_listener_has_default_impl_for_reached_end_of_stream(listener) -> None:
    listener.reached_end_of_stream()


def test_listener_has_default_impl_for_state_changed(listener) -> None:
    listener.state_changed(None, None, None)


def test_listener_has_default_impl_for_stream_changed(listener) -> None:
    listener.stream_changed(None)


def test_listener_has_default_impl_for_position_changed(listener) -> None:
    listener.position_changed(None)


def test_listener_has_default_impl_for_tags_changed(listener) -> None:
    listener.tags_changed([])
