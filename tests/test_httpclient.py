import re
from typing import TYPE_CHECKING, Any

import pytest

from mopidy import httpclient

if TYPE_CHECKING:
    from mopidy.config import ProxyConfig


@pytest.mark.parametrize(
    ("config", "expected"),
    [
        ({}, None),
        ({"hostname": ""}, None),
        ({"hostname": "proxy.lan"}, "http://proxy.lan:80"),
        ({"scheme": None, "hostname": "proxy.lan"}, "http://proxy.lan:80"),
        ({"scheme": "https", "hostname": "proxy.lan"}, "https://proxy.lan:80"),
        ({"username": "user", "hostname": "proxy.lan"}, "http://proxy.lan:80"),
        ({"password": "pass", "hostname": "proxy.lan"}, "http://proxy.lan:80"),
        ({"hostname": "proxy.lan", "port": 8080}, "http://proxy.lan:8080"),
        ({"hostname": "proxy.lan", "port": -1}, "http://proxy.lan:80"),
        ({"hostname": "proxy.lan", "port": None}, "http://proxy.lan:80"),
        ({"hostname": "proxy.lan", "port": ""}, "http://proxy.lan:80"),
        (
            {"username": "user", "password": "pass", "hostname": "proxy.lan"},
            "http://user:pass@proxy.lan:80",
        ),
    ],
)
def test_format_proxy(config: Any, expected: str | None) -> None:
    assert httpclient.format_proxy(config) == expected


def test_format_proxy_without_auth() -> None:
    config: ProxyConfig = {
        "scheme": None,
        "hostname": "proxy.lan",
        "port": None,
        "username": "user",
        "password": "pass",
    }
    formatted_proxy = httpclient.format_proxy(config, auth=False)
    assert formatted_proxy == "http://proxy.lan:80"


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        (None, r"^Mopidy/[^ ]+ CPython|/[^ ]+$"),
        ("Foo", r"^Foo Mopidy/[^ ]+ CPython|/[^ ]+$"),
        ("Foo/1.2.3", r"^Foo/1.2.3 Mopidy/[^ ]+ CPython|/[^ ]+$"),
    ],
)
def test_format_user_agent(name: str | None, expected: str) -> None:
    assert re.match(expected, httpclient.format_user_agent(name))
