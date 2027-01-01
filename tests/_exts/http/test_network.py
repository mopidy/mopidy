import socket
from unittest import mock

import pytest
from pytest_mock import MockFixture

from mopidy._exts.http import network


def test_try_ipv6_socket_when_system_claims_no_ipv6_support(
    mocker: MockFixture,
) -> None:
    mocker.patch("socket.has_ipv6", False)

    assert not network.try_ipv6_socket()


def test_try_ipv6_socket_on_system_with_broken_ipv6(mocker: MockFixture) -> None:
    mocker.patch("socket.has_ipv6", True)
    mocker.patch("socket.socket", side_effect=OSError())

    assert not network.try_ipv6_socket()


def test_with_working_ipv6(mocker: MockFixture) -> None:
    mocker.patch("socket.has_ipv6", True)
    mocker.patch("socket.socket")

    assert network.try_ipv6_socket()


@pytest.mark.parametrize(
    ("fdnames", "expected_fds"),
    [
        (None, []),
        ("", []),
        ("mpd", []),
        ("http", [3]),
        ("mpd:http", [4]),
        ("http:mpd:http", [3, 5]),
    ],
)
def test_get_systemd_sockets(
    monkeypatch: pytest.MonkeyPatch,
    mocker: MockFixture,
    fdnames: str | None,
    expected_fds: list[int],
) -> None:
    if fdnames is None:
        monkeypatch.delenv("LISTEN_FDNAMES", raising=False)
    else:
        monkeypatch.setenv("LISTEN_FDNAMES", fdnames)
    socket_mock = mocker.patch("socket.socket", autospec=True)

    sockets = network.get_systemd_sockets()

    assert len(sockets) == len(expected_fds)
    assert socket_mock.call_args_list == [mock.call(fileno=fd) for fd in expected_fds]


def test_systemd_sockets_are_non_blocking(
    monkeypatch: pytest.MonkeyPatch, mocker: MockFixture
) -> None:
    monkeypatch.setenv("LISTEN_FDNAMES", "http")
    with socket.create_server(("127.0.0.1", 0)) as server:
        mocker.patch.object(network, "SYSTEMD_FIRST_FD", server.fileno())

        [sock] = network.get_systemd_sockets()

        assert sock.getsockname() == server.getsockname()
        assert not sock.getblocking()
        sock.detach()


def test_format_hostname_prefixes_ipv4_addresses_when_ipv6_available(
    mocker: MockFixture,
) -> None:
    mocker.patch("mopidy._exts.http.network.has_ipv6", True)

    assert network.has_ipv6 is True
    assert network.format_hostname("0.0.0.0") == "::ffff:0.0.0.0"  # noqa: S104
    assert network.format_hostname("1.0.0.1") == "::ffff:1.0.0.1"


def test_format_hostname_does_nothing_when_only_ipv4_available(
    mocker: MockFixture,
) -> None:
    mocker.patch("mopidy._exts.http.network.has_ipv6", False)

    assert network.has_ipv6 is False
    assert network.format_hostname("0.0.0.0") == "0.0.0.0"  # noqa: S104
