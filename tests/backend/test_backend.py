from unittest import mock

import pytest

from mopidy import backend
from mopidy.types import Uri


def test_library_default_get_images_impl() -> None:
    library = backend.LibraryProvider(backend=mock.Mock())

    assert library.get_images([Uri("trackuri")]) == {}


def test_library_default_get_image_data_impl() -> None:
    library = backend.LibraryProvider(backend=mock.Mock())

    assert (
        library.get_image_data(
            uri=Uri("trackuri"), image_uri=Uri("imageuri"), max_size=1
        )
        is None
    )


def test_library_lookup_many_falls_back() -> None:
    library = backend.LibraryProvider(backend=mock.Mock())
    library.lookup = mock.Mock()

    library.lookup_many(uris=[Uri("dummy1:a"), Uri("dummy1:b")])

    library.lookup.assert_has_calls(
        [
            mock.call("dummy1:a"),
            mock.call("dummy1:b"),
        ],
    )


@pytest.fixture
def provider() -> backend.PlaylistsProvider:
    return backend.PlaylistsProvider(backend=mock.Mock())


def test_playlists_as_list_default_impl(provider: backend.PlaylistsProvider) -> None:
    with pytest.raises(NotImplementedError):
        provider.as_list()


def test_playlists_get_items_default_impl(provider: backend.PlaylistsProvider) -> None:
    with pytest.raises(NotImplementedError):
        provider.get_items(Uri("some uri"))
