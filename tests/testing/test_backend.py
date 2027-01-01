import logging
from unittest import mock

from mopidy.models import Image, ImageData, Playlist, Ref, SearchResult, Track
from mopidy.testing import DummyBackend, DummyServer
from tests.testing import TRACK_A

ROOT = Ref.directory(uri="dummy:/", name="dummy")
REFS = [Ref.track(uri="dummy:a", name="A"), Ref.directory(uri="dummy:d", name="D")]
SEARCH_RESULT = SearchResult(uri="dummy:search", tracks=(Track(uri="dummy:a"),))
PLAYLIST = Playlist(uri="dummy:p", name="P", tracks=(Track(uri="dummy:a", name="A"),))


def test_add_tracks_replaces_a_track_with_the_same_uri(server) -> None:
    new_track = Track(uri=TRACK_A.uri, name="new")

    server.backend.add_tracks(TRACK_A).get()
    server.backend.add_tracks(new_track).get()

    assert server.core.library.lookup(uris=[TRACK_A.uri]).get() == {
        TRACK_A.uri: [new_track]
    }


def test_browse_gives_the_root_directory(server) -> None:
    assert server.core.library.browse(None).get() == [ROOT]


def test_set_browse_result(server) -> None:
    server.backend.set_browse_result(uri=ROOT.uri, refs=REFS).get()

    assert server.core.library.browse(ROOT.uri).get() == REFS


def test_browse_with_no_result_is_empty_and_logs_a_warning(server, caplog) -> None:
    with caplog.at_level(logging.WARNING):
        assert server.core.library.browse("dummy:x").get() == []

    assert "dummy:x" in caplog.text


def test_set_images(server) -> None:
    images = [Image(uri="http://example.com/a.jpg", width=100)]
    server.backend.set_images(uri="dummy:a", images=images).get()

    assert server.core.library.get_images(["dummy:a"]).get() == {"dummy:a": images}


def test_set_image_data(server) -> None:
    image_data = ImageData(data=b"\x89PNG")
    server.backend.set_images(
        uri="dummy:a", images=[Image(uri="http://example.com/a.png")]
    ).get()
    server.backend.set_image_data(
        image_uri="http://example.com/a.png", image_data=image_data
    ).get()

    result = server.core.library.get_image_data(
        uri="dummy:a", image_uri="http://example.com/a.png"
    ).get()

    assert result == image_data


def test_image_data_with_no_result_is_none(server) -> None:
    server.backend.set_images(
        uri="dummy:a", images=[Image(uri="http://example.com/a.png")]
    ).get()

    result = server.core.library.get_image_data(
        uri="dummy:a", image_uri="http://example.com/a.png"
    ).get()

    assert result is None


def test_images_with_no_result_are_empty_and_log_no_warning(server, caplog) -> None:
    with caplog.at_level(logging.WARNING):
        assert server.core.library.get_images(["dummy:x"]).get() == {"dummy:x": []}

    assert caplog.text == ""


def test_set_search_result(server) -> None:
    server.backend.set_search_result(
        query={"artist": ["a"]}, result=SEARCH_RESULT
    ).get()

    assert server.core.library.search({"artist": ["a"]}).get() == [SEARCH_RESULT]


def test_set_search_result_with_a_string_value(server) -> None:
    server.backend.set_search_result(
        query={"artist": "abc"}, result=SEARCH_RESULT
    ).get()

    assert server.core.library.search({"artist": ["abc"]}).get() == [SEARCH_RESULT]


def test_set_search_result_is_only_for_that_combination(server, caplog) -> None:
    server.backend.set_search_result(
        query={"artist": ["a"]}, uris=["dummy:x"], exact=True, result=SEARCH_RESULT
    ).get()

    assert server.core.library.search(
        {"artist": ["a"]}, uris=["dummy:x"], exact=True
    ).get() == [SEARCH_RESULT]
    with caplog.at_level(logging.WARNING):
        assert server.core.library.search(
            {"artist": ["a"]}, uris=["dummy:x"]
        ).get() == [SearchResult()]
        assert server.core.library.search({"artist": ["a"]}, exact=True).get() == [
            SearchResult()
        ]
        assert server.core.library.search(
            {"artist": ["b"]}, uris=["dummy:x"], exact=True
        ).get() == [SearchResult()]

    assert len(caplog.records) == 3


def test_search_with_no_result_is_empty_and_logs_a_warning(server, caplog) -> None:
    with caplog.at_level(logging.WARNING):
        assert server.core.library.search(
            {"artist": ["a"]}, uris=["dummy:x"], exact=True
        ).get() == [SearchResult()]

    assert "{'artist': ['a']}" in caplog.text
    assert "['dummy:x']" in caplog.text
    assert "exact=True" in caplog.text


def test_set_distinct_result(server) -> None:
    server.backend.set_distinct_result(field="artist", values={"a", "b"}).get()

    assert server.core.library.get_distinct("artist").get() == {"a", "b"}


def test_set_distinct_result_for_track_name(server) -> None:
    server.backend.set_distinct_result(field="track_name", values={"a"}).get()

    assert server.core.library.get_distinct("track_name").get() == {"a"}


def test_set_distinct_result_is_only_for_that_query(server, caplog) -> None:
    server.backend.set_distinct_result(
        field="album", query={"artist": ["a"]}, values={"x"}
    ).get()

    assert server.core.library.get_distinct("album", {"artist": ["a"]}).get() == {"x"}
    with caplog.at_level(logging.WARNING):
        assert server.core.library.get_distinct("album").get() == set()

    assert len(caplog.records) == 1


def test_distinct_with_no_result_is_empty_and_logs_a_warning(server, caplog) -> None:
    with caplog.at_level(logging.WARNING):
        assert (
            server.core.library.get_distinct("album", {"artist": ["a"]}).get() == set()
        )

    assert "'album'" in caplog.text
    assert "{'artist': ['a']}" in caplog.text


def test_add_playlists(server) -> None:
    server.backend.add_playlists(PLAYLIST).get()

    assert server.core.playlists.as_list().get() == [
        Ref.playlist(uri="dummy:p", name="P")
    ]
    assert server.core.playlists.lookup("dummy:p").get() == PLAYLIST
    assert server.core.playlists.get_items("dummy:p").get() == [
        Ref.track(uri="dummy:a", name="A")
    ]


def test_add_playlists_replaces_a_playlist_with_the_same_uri(server) -> None:
    new_playlist = Playlist(uri=PLAYLIST.uri, name="New")

    server.backend.add_playlists(PLAYLIST).get()
    server.backend.add_playlists(new_playlist).get()

    assert server.core.playlists.lookup(PLAYLIST.uri).get() == new_playlist
    assert len(server.core.playlists.as_list().get()) == 1


def test_create_playlist(server) -> None:
    playlist = server.core.playlists.create("New").get()

    assert playlist == Playlist(uri="dummy:New", name="New")
    assert server.core.playlists.lookup(playlist.uri).get() == playlist


def test_save_playlist(server) -> None:
    server.backend.add_playlists(PLAYLIST).get()
    changed = PLAYLIST.replace(name="Changed")

    assert server.core.playlists.save(changed).get() == changed
    assert server.core.playlists.lookup(PLAYLIST.uri).get() == changed


def test_delete_playlist(server) -> None:
    server.backend.add_playlists(PLAYLIST).get()

    assert server.core.playlists.delete(PLAYLIST.uri).get() is True
    assert server.core.playlists.lookup(PLAYLIST.uri).get() is None
    assert server.core.playlists.as_list().get() == []


def test_delete_unknown_playlist(server) -> None:
    assert server.core.playlists.delete("dummy:x").get() is False


class SaveFailsBackend(DummyBackend):
    def __init__(self, config) -> None:
        super().__init__(config)
        self.playlists.save = mock.Mock(return_value=None)


def test_a_mocked_save_changes_only_save() -> None:
    with DummyServer(backend=SaveFailsBackend) as server:
        server.backend.add_playlists(PLAYLIST).get()
        created = server.core.playlists.create("New").get()

        assert server.core.playlists.save(PLAYLIST.replace(name="X")).get() is None
        assert server.core.playlists.lookup(PLAYLIST.uri).get() == PLAYLIST
        assert server.core.playlists.lookup(created.uri).get() == created
