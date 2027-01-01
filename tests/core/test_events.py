from collections.abc import Iterator
from unittest import mock

import pytest
from pytest_mock import MockerFixture

from mopidy.core import CoreListener, CoreProxy
from mopidy.models import Track
from mopidy.testing import DummyServer
from mopidy.types import Uri, UriScheme


@pytest.fixture
def send(mocker: MockerFixture) -> mock.Mock:
    return mocker.patch.object(CoreListener, "send")


@pytest.fixture
def core() -> Iterator[CoreProxy]:
    with DummyServer() as server:
        server.backend.add_tracks(
            Track(uri="dummy:a"),
            Track(uri="dummy:b"),
        ).get()
        yield server.core


def test_forwards_backend_playlists_loaded_event_to_frontends(
    core: CoreProxy, send: mock.Mock
) -> None:
    core.playlists_loaded().get()

    assert send.call_args[0][0] == "playlists_loaded"


def test_forwards_mixer_volume_changed_event_to_frontends(
    core: CoreProxy, send: mock.Mock
) -> None:
    core.volume_changed(volume=60).get()

    assert send.call_args[0][0] == "volume_changed"
    assert send.call_args[1]["volume"] == 60


def test_forwards_mixer_mute_changed_event_to_frontends(
    core: CoreProxy, send: mock.Mock
) -> None:
    core.mute_changed(mute=True).get()

    assert send.call_args[0][0] == "mute_changed"
    assert send.call_args[1]["mute"] is True


def test_tracklist_add_sends_tracklist_changed_event(
    core: CoreProxy, send: mock.Mock
) -> None:
    core.tracklist.add(uris=[Uri("dummy:a")]).get()

    assert send.call_args[0][0] == "tracklist_changed"


def test_tracklist_clear_sends_tracklist_changed_event(
    core: CoreProxy, send: mock.Mock
) -> None:
    core.tracklist.add(uris=[Uri("dummy:a")]).get()

    core.tracklist.clear().get()

    assert send.call_args[0][0] == "tracklist_changed"


def test_tracklist_move_sends_tracklist_changed_event(
    core: CoreProxy, send: mock.Mock
) -> None:
    core.tracklist.add(uris=[Uri("dummy:a"), Uri("dummy:b")]).get()

    core.tracklist.move(0, 1, 1).get()

    assert send.call_args[0][0] == "tracklist_changed"


def test_tracklist_remove_sends_tracklist_changed_event(
    core: CoreProxy, send: mock.Mock
) -> None:
    core.tracklist.add(uris=[Uri("dummy:a")]).get()

    core.tracklist.remove({"uri": ["dummy:a"]}).get()

    assert send.call_args[0][0] == "tracklist_changed"


def test_tracklist_shuffle_sends_tracklist_changed_event(
    core: CoreProxy, send: mock.Mock
) -> None:
    core.tracklist.add(uris=[Uri("dummy:a"), Uri("dummy:b")]).get()

    core.tracklist.shuffle().get()

    assert send.call_args[0][0] == "tracklist_changed"


def test_playlists_refresh_sends_playlists_loaded_event(
    core: CoreProxy, send: mock.Mock
) -> None:
    core.playlists.refresh().get()

    assert send.call_args[0][0] == "playlists_loaded"


def test_playlists_refresh_uri_sends_playlists_loaded_event(
    core: CoreProxy, send: mock.Mock
) -> None:
    core.playlists.refresh(uri_scheme=UriScheme("dummy")).get()

    assert send.call_args[0][0] == "playlists_loaded"


def test_playlists_create_sends_playlist_changed_event(
    core: CoreProxy, send: mock.Mock
) -> None:
    core.playlists.create("foo").get()

    assert send.call_args[0][0] == "playlist_changed"


def test_playlists_delete_sends_playlist_deleted_event(
    core: CoreProxy, send: mock.Mock
) -> None:
    playlist = core.playlists.create("foo").get()
    assert playlist is not None

    core.playlists.delete(playlist.uri).get()

    assert send.call_args[0][0] == "playlist_deleted"


def test_playlists_save_sends_playlist_changed_event(
    core: CoreProxy, send: mock.Mock
) -> None:
    playlist = core.playlists.create("foo").get()
    assert playlist is not None
    playlist = playlist.replace(name="bar")

    core.playlists.save(playlist).get()

    assert send.call_args[0][0] == "playlist_changed"
