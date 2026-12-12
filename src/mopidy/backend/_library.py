# ruff: noqa: ARG002

from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING

import pykka
from pykka.typing import proxy_field, proxy_method

if TYPE_CHECKING:
    from mopidy.models import Image, ImageData, Ref, SearchResult, Track
    from mopidy.types import DistinctField, Query, SearchField, Uri

    from ._backend import Backend


@pykka.traversable
class LibraryProvider:
    """A library provider provides a library of music to Mopidy."""

    root_directory: Ref | None = None
    """A [Ref.directory][mopidy.models.Ref.directory] with a URI and name set,
    representing the root of this library's browse tree. URIs must use one of
    the schemes supported by the backend, and name should be set to a
    human-friendly value.

    *MUST be set by any class that implements* [browse][].
    """

    def __init__(self, backend: Backend) -> None:
        self.backend = backend

    def browse(self, uri: Uri) -> list[Ref]:
        """See [mopidy.core.LibraryController.browse][].

        If you implement this method, make sure to also set [root_directory][].

        *MAY be implemented by subclass.*
        """
        return []

    def get_distinct(
        self,
        field: DistinctField,
        query: Query[SearchField] | None = None,
    ) -> set[str]:
        """See [mopidy.core.LibraryController.get_distinct][].

        *MAY be implemented by subclass.*

        Default implementation will simply return an empty set.

        Note that backends should always return an empty set for unexpected
        field types.
        """
        return set()

    def get_images(self, uris: Iterable[Uri]) -> dict[Uri, list[Image]]:
        """See [mopidy.core.LibraryController.get_images][].

        *MAY be implemented by subclass.*

        Default implementation will simply return an empty dictionary.
        """
        return {}

    def get_image_data(
        self,
        *,
        uri: Uri,
        image_uri: Uri,
        max_size: int,
    ) -> ImageData | None:
        """See [mopidy.core.LibraryController.get_image_data][].

        *MAY be implemented by subclass.*

        Core only calls this with an `image_uri` that this backend's
        [get_images][] returned for `uri`, so the backend doesn't have to
        guard against arbitrary image URIs from clients.

        Return the whole image, and set
        [ImageData.mime_type][mopidy.models.ImageData.mime_type] if known.
        Return `None` if the image can't be found or read, or if it is larger
        than `max_size` bytes. Check the size before reading the image if
        possible, so a large image is never read into memory.

        Default implementation will simply return `None`.

        Args:
            uri: The track, album, or other URI the image belongs to.
            image_uri: The URI of the image, as returned by [get_images][].
            max_size: The maximum size of the image in bytes.
        """
        return None

    def lookup_many(self, uris: Iterable[Uri]) -> dict[Uri, list[Track]]:
        """See [mopidy.core.LibraryController.lookup][].

        *MUST be implemented by subclass.*
        """
        return {uri: self.lookup(uri) for uri in uris}

    def lookup(self, uri: Uri) -> list[Track]:
        """See [mopidy.core.LibraryController.lookup][].

        *MUST be implemented by subclass if [lookup_many][] is not implemented.*

        Deprecated: Implement [lookup_many][] instead. If [lookup_many][] is
        implemented, Mopidy will never call this method on a backend.
        """
        raise NotImplementedError

    def refresh(self, uri: Uri | None = None) -> None:
        """See [mopidy.core.LibraryController.refresh][].

        *MAY be implemented by subclass.*
        """

    def search(
        self,
        query: Query[SearchField],
        uris: Iterable[Uri] | None = None,
        exact: bool = False,
    ) -> SearchResult | None:
        """See [mopidy.core.LibraryController.search][].

        *MAY be implemented by subclass.*
        """
        return None


class LibraryProviderProxy:
    root_directory = proxy_field(LibraryProvider.root_directory)
    browse = proxy_method(LibraryProvider.browse)
    get_distinct = proxy_method(LibraryProvider.get_distinct)
    get_images = proxy_method(LibraryProvider.get_images)
    get_image_data = proxy_method(LibraryProvider.get_image_data)
    lookup_many = proxy_method(LibraryProvider.lookup_many)
    lookup = proxy_method(LibraryProvider.lookup)
    refresh = proxy_method(LibraryProvider.refresh)
    search = proxy_method(LibraryProvider.search)
