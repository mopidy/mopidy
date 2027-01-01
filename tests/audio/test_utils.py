from mopidy.audio._utils import supported_uri_schemes
from mopidy.types import UriScheme


def test_supported_uri_schemes_keeps_the_schemes_gstreamer_handles() -> None:
    result = supported_uri_schemes([UriScheme("file")])

    assert result == {UriScheme("file")}


def test_supported_uri_schemes_drops_the_schemes_it_does_not_handle() -> None:
    result = supported_uri_schemes([UriScheme("no-such-scheme")])

    assert result == set()


def test_supported_uri_schemes_keeps_only_the_handled_schemes_from_a_mix() -> None:
    result = supported_uri_schemes([UriScheme("file"), UriScheme("no-such-scheme")])

    assert result == {UriScheme("file")}
