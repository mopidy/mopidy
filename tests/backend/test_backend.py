from unittest import mock

import pytest

from mopidy import backend


def test_library_default_get_images_impl() -> None:
    library = backend.LibraryProvider(backend=None)

    assert library.get_images(["trackuri"]) == {}


def test_library_default_get_image_data_impl() -> None:
    library = backend.LibraryProvider(backend=None)

    assert (
        library.get_image_data(uri="trackuri", image_uri="imageuri", max_size=1) is None
    )


def test_library_lookup_many_falls_back() -> None:
    library = backend.LibraryProvider(backend=None)
    library.lookup = mock.Mock()

    library.lookup_many(uris=["dummy1:a", "dummy1:b"])

    library.lookup.assert_has_calls(
        [
            mock.call("dummy1:a"),
            mock.call("dummy1:b"),
        ],
    )


@pytest.fixture
def provider():
    return backend.PlaylistsProvider(backend=None)


def test_playlists_as_list_default_impl(provider) -> None:
    with pytest.raises(NotImplementedError):
        provider.as_list()


def test_playlists_get_items_default_impl(provider) -> None:
    with pytest.raises(NotImplementedError):
        provider.get_items("some uri")
