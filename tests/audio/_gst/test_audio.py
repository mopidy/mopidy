import threading
import time
from typing import Any, ClassVar, cast
from unittest import mock

import pykka
import pytest

from mopidy._lib import paths
from mopidy._lib.gi import Gst
from mopidy.audio._api import AudioProxy
from mopidy.audio._gst import GstAudio
from mopidy.audio._gst.pipeline import GstPlaybackPipeline
from mopidy.audio._gst.types import GstState
from mopidy.audio._listener import AudioListener
from mopidy.config import Config
from mopidy.types import DurationMs, PlaybackState
from tests import path_to_data_dir


class BaseTest:
    uris: ClassVar[list[str]] = [
        paths.path_to_uri(path_to_data_dir("song1.wav")),
        paths.path_to_uri(path_to_data_dir("song2.wav")),
    ]

    def setup_method(self) -> None:
        config = {
            "audio": {
                "buffer_time": None,
                "mixer": "foomixer",
                "mixer_volume": None,
                "output": "testoutput",
                "visualizer": None,
            },
            "proxy": {"hostname": ""},
        }
        self.song_uri = paths.path_to_uri(path_to_data_dir("song1.wav"))
        self.audio = cast(AudioProxy, GstAudio.start(config=config, mixer=None).proxy())

    def teardown_method(self) -> None:
        pykka.ActorRegistry.stop_all()


class TestAudio(BaseTest):
    def test_start_playback_existing_file(self) -> None:
        self.audio.prepare_change()
        self.audio.set_uri(self.uris[0])
        assert self.audio.start_playback().get()

    def test_start_playback_non_existing_file(self) -> None:
        self.audio.prepare_change()
        self.audio.set_uri(self.uris[0] + "bogus")
        assert not self.audio.start_playback().get()

    def test_pause_playback_while_playing(self) -> None:
        self.audio.prepare_change()
        self.audio.set_uri(self.uris[0])
        self.audio.start_playback()
        assert self.audio.pause_playback().get()

    def test_stop_playback_while_playing(self) -> None:
        self.audio.prepare_change()
        self.audio.set_uri(self.uris[0])
        self.audio.start_playback()
        assert self.audio.stop_playback().get()

    @pytest.mark.skip(reason="Not implemented")
    def test_deliver_data(self) -> None:
        pass  # TODO: Implement test

    @pytest.mark.skip(reason="Not implemented")
    def test_end_of_data_stream(self) -> None:
        pass  # TODO: Implement test

    @pytest.mark.skip(reason="Not implemented")
    def test_set_mute(self) -> None:
        pass  # TODO: Implement test

    @pytest.mark.skip(reason="Not implemented")
    def test_set_state_encapsulation(self) -> None:
        pass  # TODO: Implement test

    @pytest.mark.skip(reason="Not implemented")
    def test_set_position(self) -> None:
        pass  # TODO: Implement test

    @pytest.mark.skip(reason="Not implemented")
    def test_invalid_output_raises_error(self) -> None:
        pass  # TODO: Implement test


class DummyAudioListener(pykka.ThreadingActor, AudioListener):
    def __init__(self) -> None:
        super().__init__()
        self.events: list[tuple[str, dict[str, Any]]] = []
        self.waiters: dict[str, threading.Event] = {}

    def on_event(self, event: str, **kwargs: Any) -> None:
        self.events.append((event, kwargs))
        if event in self.waiters:
            self.waiters[event].set()

    def wait(self, event: str) -> threading.Event:
        self.waiters[event] = threading.Event()
        return self.waiters[event]

    def get_events(self) -> list[tuple[str, dict[str, Any]]]:
        return self.events

    def clear_events(self) -> None:
        self.events = []


class TestAudioEvent(BaseTest):
    def setup_method(self) -> None:
        super().setup_method()
        self.listener = DummyAudioListener.start().proxy()

    def assert_event(self, event: str, **kwargs: Any) -> None:
        # Bus messages reach the listener through two actors now, so the
        # event can arrive shortly after the state change completes.
        deadline = time.monotonic() + 1.0
        while (event, kwargs) not in self.listener.get_events().get():
            if time.monotonic() > deadline:
                msg = f"Event {event!r} with {kwargs!r} never arrived"
                raise AssertionError(msg)
            time.sleep(0.005)

    def assert_not_event(self, event: str, **kwargs: Any) -> None:
        assert (event, kwargs) not in self.listener.get_events().get()

    # TODO: test without uri set, with bad uri and gapless...
    # TODO: playing->playing triggered by seek should be removed
    # TODO: codify expected state after EOS
    # TODO: consider returning a future or a threading event?

    def test_state_change_stopped_to_playing_event(self) -> None:
        self.audio.prepare_change()
        self.audio.set_uri(self.uris[0])
        self.audio.start_playback()

        self.audio.testing_gst__wait_for_state_change().get()
        self.assert_event(
            "state_changed",
            old_state=PlaybackState.STOPPED,
            new_state=PlaybackState.PLAYING,
            target_state=None,
        )

    def test_state_change_stopped_to_paused_event(self) -> None:
        self.audio.prepare_change()
        self.audio.set_uri(self.uris[0])
        self.audio.pause_playback()

        self.audio.testing_gst__wait_for_state_change().get()
        self.assert_event(
            "state_changed",
            old_state=PlaybackState.STOPPED,
            new_state=PlaybackState.PAUSED,
            target_state=None,
        )

    def test_state_change_paused_to_playing_event(self) -> None:
        self.audio.prepare_change()
        self.audio.set_uri(self.uris[0])
        self.audio.pause_playback()

        self.audio.testing_gst__wait_for_state_change()
        self.listener.clear_events()
        self.audio.start_playback()

        self.audio.testing_gst__wait_for_state_change().get()
        self.assert_event(
            "state_changed",
            old_state=PlaybackState.PAUSED,
            new_state=PlaybackState.PLAYING,
            target_state=None,
        )

    def test_state_change_paused_to_stopped_event(self) -> None:
        self.audio.prepare_change()
        self.audio.set_uri(self.uris[0])
        self.audio.pause_playback()

        self.audio.testing_gst__wait_for_state_change()
        self.listener.clear_events()
        self.audio.stop_playback()

        self.audio.testing_gst__wait_for_state_change().get()
        self.assert_event(
            "state_changed",
            old_state=PlaybackState.PAUSED,
            new_state=PlaybackState.STOPPED,
            target_state=None,
        )

    def test_state_change_playing_to_paused_event(self) -> None:
        self.audio.prepare_change()
        self.audio.set_uri(self.uris[0])
        self.audio.start_playback()

        self.audio.testing_gst__wait_for_state_change()
        self.listener.clear_events()
        self.audio.pause_playback()

        self.audio.testing_gst__wait_for_state_change().get()
        self.assert_event(
            "state_changed",
            old_state=PlaybackState.PLAYING,
            new_state=PlaybackState.PAUSED,
            target_state=None,
        )

    def test_state_change_playing_to_stopped_event(self) -> None:
        self.audio.prepare_change()
        self.audio.set_uri(self.uris[0])
        self.audio.start_playback()

        self.audio.testing_gst__wait_for_state_change()
        self.listener.clear_events()
        self.audio.stop_playback()

        self.audio.testing_gst__wait_for_state_change().get()
        self.assert_event(
            "state_changed",
            old_state=PlaybackState.PLAYING,
            new_state=PlaybackState.STOPPED,
            target_state=None,
        )

    def test_stream_changed_event_on_playing(self) -> None:
        self.audio.prepare_change()
        self.audio.set_uri(self.uris[0])
        self.listener.clear_events()
        self.audio.start_playback()

        # Since we are going from stopped to playing, the state change is
        # enough to ensure the stream changed.
        self.audio.testing_gst__wait_for_state_change().get()
        self.assert_event("stream_changed", uri=self.uris[0])

    def test_stream_changed_event_on_multiple_changes(self) -> None:
        self.audio.prepare_change()
        self.audio.set_uri(self.uris[0])
        self.listener.clear_events()
        self.audio.start_playback()

        self.audio.testing_gst__wait_for_state_change().get()
        self.assert_event("stream_changed", uri=self.uris[0])

        self.audio.prepare_change()
        self.audio.set_uri(self.uris[1])
        self.audio.pause_playback()

        self.audio.testing_gst__wait_for_state_change().get()
        self.assert_event("stream_changed", uri=self.uris[1])

    def test_stream_changed_event_on_playing_to_paused(self) -> None:
        self.audio.prepare_change()
        self.audio.set_uri(self.uris[0])
        self.listener.clear_events()
        self.audio.start_playback()

        self.audio.testing_gst__wait_for_state_change().get()
        self.assert_event("stream_changed", uri=self.uris[0])

        self.listener.clear_events()
        self.audio.pause_playback()

        self.audio.testing_gst__wait_for_state_change().get()
        self.assert_not_event("stream_changed", uri=self.uris[0])

    def test_stream_changed_event_on_paused_to_stopped(self) -> None:
        self.audio.prepare_change()
        self.audio.set_uri(self.uris[0])
        self.audio.pause_playback()

        self.audio.testing_gst__wait_for_state_change()
        self.listener.clear_events()
        self.audio.stop_playback()

        self.audio.testing_gst__wait_for_state_change().get()
        self.assert_event("stream_changed", uri=None)

    def test_position_changed_on_pause(self) -> None:
        self.audio.prepare_change()
        self.audio.set_uri(self.uris[0])
        self.audio.pause_playback()
        self.audio.testing_gst__wait_for_state_change()

        self.audio.testing_gst__wait_for_state_change().get()
        self.assert_event("position_changed", position=0)

    def test_stream_changed_event_on_paused_to_playing(self) -> None:
        self.audio.prepare_change()
        self.audio.set_uri(self.uris[0])
        self.listener.clear_events()
        self.audio.pause_playback()

        self.audio.testing_gst__wait_for_state_change().get()
        self.assert_event("stream_changed", uri=self.uris[0])

        self.listener.clear_events()
        self.audio.start_playback()

        self.audio.testing_gst__wait_for_state_change().get()
        self.assert_not_event("stream_changed", uri=self.uris[0])

    def test_position_changed_on_play(self) -> None:
        self.audio.prepare_change()
        self.audio.set_uri(self.uris[0])
        self.audio.start_playback()
        self.audio.testing_gst__wait_for_state_change()

        self.audio.testing_gst__wait_for_state_change().get()
        self.assert_event("position_changed", position=0)

    def test_position_changed_on_seek_while_stopped(self) -> None:
        self.audio.prepare_change()
        self.audio.set_uri(self.uris[0])
        self.audio.set_position(DurationMs(2000))

        self.audio.testing_gst__wait_for_state_change().get()
        self.assert_not_event("position_changed", position=0)

    def test_position_changed_on_seek_after_play(self) -> None:
        self.audio.prepare_change()
        self.audio.set_uri(self.uris[0])
        self.audio.start_playback()

        self.audio.testing_gst__wait_for_state_change()
        self.listener.clear_events()
        self.audio.set_position(DurationMs(2000))

        self.audio.testing_gst__wait_for_state_change().get()
        self.assert_event("position_changed", position=2000)

    def test_position_changed_on_seek_after_pause(self) -> None:
        self.audio.prepare_change()
        self.audio.set_uri(self.uris[0])
        self.audio.pause_playback()

        self.audio.testing_gst__wait_for_state_change()
        self.listener.clear_events()
        self.audio.set_position(DurationMs(2000))

        self.audio.testing_gst__wait_for_state_change().get()
        self.assert_event("position_changed", position=2000)

    def test_tags_changed_on_playback(self) -> None:
        self.audio.prepare_change()
        self.audio.set_uri(self.uris[0])
        self.audio.start_playback()
        self.audio.testing_gst__wait_for_state_change().get()

        self.assert_event("tags_changed", tags=mock.ANY)

    # Unlike the other events, having the state changed done is not
    # enough to ensure our event is called. So we setup a threading
    # event that we can wait for with a timeout while the track playback
    # completes.

    def test_stream_changed_event_on_paused(self) -> None:
        event = self.listener.wait("stream_changed").get()

        self.audio.prepare_change()
        self.audio.set_uri(self.uris[0])
        self.audio.pause_playback().get()
        self.audio.testing_gst__wait_for_state_change().get()

        if not event.wait(timeout=1.0):
            pytest.fail("Stream changed not reached within deadline")

        self.assert_event("stream_changed", uri=self.uris[0])

    def test_reached_end_of_stream_event(self) -> None:
        event = self.listener.wait("reached_end_of_stream").get()

        self.audio.prepare_change()
        self.audio.set_uri(self.uris[0])
        self.audio.start_playback()
        self.audio.testing_gst__wait_for_state_change().get()

        if not event.wait(timeout=1.0):
            pytest.fail("End of stream not reached within deadline")

        assert not self.audio.get_current_tags().get()

    def test_gapless(self) -> None:
        uris = self.uris[1:]
        event = self.listener.wait("reached_end_of_stream").get()

        def callback() -> None:
            if uris:
                self.audio.set_uri(uris.pop()).get()

        self.audio.set_about_to_finish_callback(callback).get()

        self.audio.prepare_change()
        self.audio.set_uri(self.uris[0])
        self.audio.start_playback()

        self.audio.testing_gst__wait_for_state_change().get()

        self.audio.testing_gst__wait_for_state_change().get()
        if not event.wait(timeout=1.0):
            pytest.fail("EOS not received")

        # Check that both uris got played
        self.assert_event("stream_changed", uri=self.uris[0])
        self.assert_event("stream_changed", uri=self.uris[1])

        # Check that events counts check out.
        keys = [k for k, v in self.listener.get_events().get()]
        assert keys.count("stream_changed") == 2
        assert keys.count("position_changed") == 2
        assert keys.count("state_changed") == 1
        assert keys.count("reached_end_of_stream") == 1

        # TODO: test tag states within gaples

    def test_source_setup(self) -> None:
        mock_callback = mock.Mock()

        self.audio.prepare_change()
        self.audio.set_source_setup_callback(mock_callback).get()
        self.audio.set_uri(self.uris[0])
        self.audio.start_playback()

        self.audio.testing_gst__wait_for_state_change().get()

        mock_callback.assert_called_once()

    # TODO: this does not belong in this testcase
    def test_current_tags_are_blank_to_begin_with(self) -> None:
        assert not self.audio.get_current_tags().get()

    def test_current_tags_blank_after_end_of_stream(self) -> None:
        event = self.listener.wait("reached_end_of_stream").get()

        self.audio.prepare_change()
        self.audio.set_uri(self.uris[0])
        self.audio.start_playback()

        self.audio.testing_gst__wait_for_state_change().get()

        if not event.wait(timeout=1.0):
            pytest.fail("EOS not received")

        assert not self.audio.get_current_tags().get()

    def test_current_tags_stored(self) -> None:
        event = self.listener.wait("reached_end_of_stream").get()
        tags = []

        def callback() -> None:
            tags.append(self.audio.get_current_tags().get())

        self.audio.set_about_to_finish_callback(callback).get()

        self.audio.prepare_change()
        self.audio.set_uri(self.uris[0])
        self.audio.start_playback()

        self.audio.testing_gst__wait_for_state_change().get()

        if not event.wait(timeout=1.0):
            pytest.fail("EOS not received")

        assert tags[0]

    # TODO: test that we reset when we expect between songs


@pytest.fixture
def gst_audio() -> GstAudio:
    # Not started as an actor, so there is no real playbin.
    return GstAudio(config=Config({"proxy": {}}), mixer=None)


@pytest.fixture
def pipeline(gst_audio: GstAudio) -> mock.Mock:
    # The pipeline owns the elements, so inject a fake one.
    gst_audio._pipeline = mock.Mock(spec=GstPlaybackPipeline)
    return gst_audio._pipeline


@pytest.fixture
def source() -> mock.Mock:
    source = mock.MagicMock()
    source.props = mock.Mock(spec=["is_live"])
    return source


def test_state_starts_as_stopped(gst_audio: GstAudio) -> None:
    assert gst_audio.state == PlaybackState.STOPPED


def test_state_does_not_change_when_in_gst_ready_state(gst_audio: GstAudio) -> None:
    gst_audio._on_gst_state_changed(
        GstState.NULL,
        GstState.READY,
        GstState.VOID_PENDING,
    )

    assert gst_audio.state == PlaybackState.STOPPED


def test_state_changes_from_stopped_to_playing_on_play(gst_audio: GstAudio) -> None:
    gst_audio._on_gst_state_changed(
        GstState.NULL,
        GstState.READY,
        GstState.PLAYING,
    )
    gst_audio._on_gst_state_changed(
        GstState.READY,
        GstState.PAUSED,
        GstState.PLAYING,
    )
    gst_audio._on_gst_state_changed(
        GstState.PAUSED,
        GstState.PLAYING,
        GstState.VOID_PENDING,
    )

    assert gst_audio.state == PlaybackState.PLAYING


def test_state_changes_from_playing_to_paused_on_pause(gst_audio: GstAudio) -> None:
    gst_audio.state = PlaybackState.PLAYING

    gst_audio._on_gst_state_changed(
        GstState.PLAYING,
        GstState.PAUSED,
        GstState.VOID_PENDING,
    )

    assert gst_audio.state == PlaybackState.PAUSED


def test_state_changes_from_playing_to_stopped_on_stop(gst_audio: GstAudio) -> None:
    gst_audio.state = PlaybackState.PLAYING

    gst_audio._on_gst_state_changed(
        GstState.PLAYING,
        GstState.PAUSED,
        GstState.NULL,
    )
    gst_audio._on_gst_state_changed(
        GstState.PAUSED,
        GstState.READY,
        GstState.NULL,
    )
    # We never get the following call, so the logic must work without it
    # gst_audio._on_gst_state_changed(
    #     GstState.READY, GstState.NULL, GstState.VOID_PENDING)

    assert gst_audio.state == PlaybackState.STOPPED


def test_buffering_pause_when_buffer_empty(
    gst_audio: GstAudio, pipeline: mock.Mock
) -> None:
    gst_audio.start_playback()
    pipeline.set_state.assert_called_with(GstState.PLAYING)
    pipeline.set_state.reset_mock()

    gst_audio._on_gst_buffering(0, Gst.BufferingMode.STREAM)
    pipeline.set_state.assert_called_with(GstState.PAUSED)
    assert gst_audio._buffering


def test_buffering_stay_paused_when_buffering_finished(
    gst_audio: GstAudio, pipeline: mock.Mock
) -> None:
    gst_audio.pause_playback()
    pipeline.set_state.assert_called_with(GstState.PAUSED)
    pipeline.set_state.reset_mock()

    gst_audio._on_gst_buffering(100, Gst.BufferingMode.STREAM)
    assert pipeline.set_state.call_count == 0
    assert not gst_audio._buffering


def test_buffering_change_to_paused_while_buffering(
    gst_audio: GstAudio, pipeline: mock.Mock
) -> None:
    gst_audio.start_playback()
    pipeline.set_state.assert_called_with(GstState.PLAYING)
    pipeline.set_state.reset_mock()

    gst_audio._on_gst_buffering(0, Gst.BufferingMode.STREAM)
    pipeline.set_state.assert_called_with(GstState.PAUSED)
    gst_audio.pause_playback()
    pipeline.set_state.reset_mock()

    gst_audio._on_gst_buffering(100, Gst.BufferingMode.STREAM)
    assert pipeline.set_state.call_count == 0
    assert not gst_audio._buffering


def test_buffering_change_to_stopped_while_buffering(
    gst_audio: GstAudio, pipeline: mock.Mock
) -> None:
    gst_audio.start_playback()
    pipeline.set_state.assert_called_with(GstState.PLAYING)
    pipeline.set_state.reset_mock()

    gst_audio._on_gst_buffering(0, Gst.BufferingMode.STREAM)
    pipeline.set_state.assert_called_with(GstState.PAUSED)
    pipeline.set_state.reset_mock()

    gst_audio.stop_playback()
    pipeline.set_state.assert_called_with(GstState.NULL)
    assert not gst_audio._buffering


def test_source_setup_not_live_mode(gst_audio: GstAudio, source: mock.Mock) -> None:
    gst_audio._live_stream = False

    gst_audio._on_gst_source_setup(mock.Mock(), source)

    source.set_live.assert_not_called()


def test_source_setup_live_mode(gst_audio: GstAudio, source: mock.Mock) -> None:
    gst_audio._live_stream = True

    gst_audio._on_gst_source_setup(mock.Mock(), source)

    source.set_live.assert_called_with(True)


def test_source_setup_callback(gst_audio: GstAudio, source: mock.Mock) -> None:
    mock_callback = mock.MagicMock()
    gst_audio.set_source_setup_callback(mock_callback)

    gst_audio._on_gst_source_setup(mock.Mock(), source)

    mock_callback.assert_called_once_with(source)

    gst_audio.set_source_setup_callback(None)  # ty: ignore[invalid-argument-type]

    gst_audio._on_gst_source_setup(mock.Mock(), source)

    mock_callback.assert_called_once()
