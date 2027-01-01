from importlib.metadata import version

import pytest

import mopidy


def test_version_attribute_is_deprecated() -> None:
    with pytest.deprecated_call():
        result = mopidy.__version__

    assert result == version("mopidy")


def test_unknown_attribute_raises_attribute_error() -> None:
    with pytest.raises(AttributeError, match="no attribute 'foo'"):
        _ = mopidy.foo  # ty: ignore[unresolved-attribute]
