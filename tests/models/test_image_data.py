import pydantic
import pytest

from mopidy.models import ImageData

BINARY = bytes(range(256))


def test_data() -> None:
    assert ImageData(data=BINARY).data == BINARY


def test_is_immutable() -> None:
    image_data = ImageData(data=b"x")

    with pytest.raises(pydantic.ValidationError):
        image_data.data = b"y"  # ty: ignore[invalid-assignment]


def test_repr_does_not_include_data() -> None:
    assert "data" not in repr(ImageData(data=BINARY))


def test_serialize_encodes_data_as_base64() -> None:
    image_data = ImageData(data=b"\xff\xd8\xff")

    assert image_data.serialize() == {
        "__model__": "ImageData",
        "data": "/9j/",
    }


def test_json_round_trip() -> None:
    image_data = ImageData(data=BINARY)

    result = ImageData.model_validate_json(image_data.model_dump_json(by_alias=True))

    assert result == image_data


def test_invalid_base64_is_rejected() -> None:
    with pytest.raises(pydantic.ValidationError):
        ImageData.model_validate_json('{"data": "not base64!"}')
