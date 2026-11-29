import logging

from mopidy.models import Image, Ref, SearchResult, Track
from tests.testing import TRACK_A

ROOT = Ref.directory(uri="dummy:/", name="dummy")
REFS = [Ref.track(uri="dummy:a", name="A"), Ref.directory(uri="dummy:d", name="D")]
SEARCH_RESULT = SearchResult(uri="dummy:search", tracks=(Track(uri="dummy:a"),))


def test_add_tracks_replaces_a_track_with_the_same_uri(server):
    new_track = Track(uri=TRACK_A.uri, name="new")

    server.backend.add_tracks(TRACK_A).get()
    server.backend.add_tracks(new_track).get()

    assert server.core.library.lookup(uris=[TRACK_A.uri]).get() == {
        TRACK_A.uri: [new_track]
    }


def test_browse_gives_the_root_directory(server):
    assert server.core.library.browse(None).get() == [ROOT]


def test_set_browse_result(server):
    server.backend.set_browse_result(uri=ROOT.uri, refs=REFS).get()

    assert server.core.library.browse(ROOT.uri).get() == REFS


def test_browse_with_no_result_is_empty_and_logs_a_warning(server, caplog):
    with caplog.at_level(logging.WARNING):
        assert server.core.library.browse("dummy:x").get() == []

    assert "dummy:x" in caplog.text


def test_set_images(server):
    images = [Image(uri="http://example.com/a.jpg", width=100)]
    server.backend.set_images(uri="dummy:a", images=images).get()

    assert server.core.library.get_images(["dummy:a"]).get() == {
        "dummy:a": tuple(images)
    }


def test_images_with_no_result_are_empty_and_log_no_warning(server, caplog):
    with caplog.at_level(logging.WARNING):
        assert server.core.library.get_images(["dummy:x"]).get() == {"dummy:x": ()}

    assert caplog.text == ""


def test_set_search_result(server):
    server.backend.set_search_result(
        query={"artist": ["a"]}, result=SEARCH_RESULT
    ).get()

    assert server.core.library.search({"artist": ["a"]}).get() == [SEARCH_RESULT]


def test_set_search_result_with_a_string_value(server):
    server.backend.set_search_result(
        query={"artist": "abc"}, result=SEARCH_RESULT
    ).get()

    assert server.core.library.search({"artist": ["abc"]}).get() == [SEARCH_RESULT]


def test_set_search_result_is_only_for_that_combination(server, caplog):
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


def test_search_with_no_result_is_empty_and_logs_a_warning(server, caplog):
    with caplog.at_level(logging.WARNING):
        assert server.core.library.search(
            {"artist": ["a"]}, uris=["dummy:x"], exact=True
        ).get() == [SearchResult()]

    assert "{'artist': ['a']}" in caplog.text
    assert "['dummy:x']" in caplog.text
    assert "exact=True" in caplog.text


def test_set_distinct_result(server):
    server.backend.set_distinct_result(field="artist", values={"a", "b"}).get()

    assert server.core.library.get_distinct("artist").get() == {"a", "b"}


def test_set_distinct_result_for_track_name(server):
    server.backend.set_distinct_result(field="track_name", values={"a"}).get()

    assert server.core.library.get_distinct("track_name").get() == {"a"}


def test_set_distinct_result_is_only_for_that_query(server, caplog):
    server.backend.set_distinct_result(
        field="album", query={"artist": ["a"]}, values={"x"}
    ).get()

    assert server.core.library.get_distinct("album", {"artist": ["a"]}).get() == {"x"}
    with caplog.at_level(logging.WARNING):
        assert server.core.library.get_distinct("album").get() == set()

    assert len(caplog.records) == 1


def test_distinct_with_no_result_is_empty_and_logs_a_warning(server, caplog):
    with caplog.at_level(logging.WARNING):
        assert (
            server.core.library.get_distinct("album", {"artist": ["a"]}).get() == set()
        )

    assert "'album'" in caplog.text
    assert "{'artist': ['a']}" in caplog.text
