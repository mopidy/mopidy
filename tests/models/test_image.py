import pydantic
import pytest

from mopidy.types import Uri
from tests.factories import ImageFactory


def test_uri() -> None:
    uri = "an_uri"
    image = ImageFactory.build(uri=uri)
    assert image.uri == uri
    with pytest.raises(pydantic.ValidationError):
        image.uri = Uri("")  # ty: ignore[invalid-assignment]


def test_width() -> None:
    image = ImageFactory.build(uri="uri", width=100)
    assert image.width == 100
    with pytest.raises(pydantic.ValidationError):
        image.width = None  # ty: ignore[invalid-assignment]


def test_height() -> None:
    image = ImageFactory.build(uri="uri", height=100)
    assert image.height == 100
    with pytest.raises(pydantic.ValidationError):
        image.height = None  # ty: ignore[invalid-assignment]
