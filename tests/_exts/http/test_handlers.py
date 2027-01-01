from collections.abc import Awaitable, Iterator, Mapping
from typing import Any

import pytest
import tornado.httpclient
import tornado.websocket
from tornado.httputil import HTTPHeaders

from mopidy._exts.http import handlers
from mopidy._lib.version import get_version
from tests._exts.http.conftest import TornadoServer


def test_static_default_filename(http_server: TornadoServer) -> None:
    response = http_server.fetch("/teststatic/", method="GET")

    assert response.code == 200
    assert response.headers["X-Mopidy-Version"] == get_version()
    assert response.headers["Cache-Control"] == "no-cache"


def ws_connect(
    server: TornadoServer, **kwargs: Any
) -> Awaitable[tornado.websocket.WebSocketClientConnection]:
    conn_kwargs: dict[str, Any] = {
        "url": server.get_url("/mopidy/ws").replace("http", "ws"),
    }
    conn_kwargs.update(kwargs)
    request = tornado.httpclient.HTTPRequest(**conn_kwargs)
    return tornado.websocket.websocket_connect(request)


def test_ws_invalid_json_rpc_request_doesnt_crash_handler(
    http_server: TornadoServer,
) -> None:
    async def run() -> None:
        # An uncaught error would result in no message, so this is just a
        # simplistic test to verify this.
        conn = await ws_connect(http_server)
        conn.write_message("invalid request")
        message = await conn.read_message()
        assert message

    http_server.run_sync(run)


def test_ws_broadcast_makes_it_to_client(http_server: TornadoServer) -> None:
    async def run() -> None:
        conn = await ws_connect(http_server)
        handlers.WebSocketHandler.broadcast("message", http_server.io_loop)
        message = await conn.read_message()
        assert message == "message"

    http_server.run_sync(run)


def test_ws_broadcast_to_client_that_just_closed_connection(
    http_server: TornadoServer,
) -> None:
    async def run() -> None:
        conn = await ws_connect(http_server)
        conn.stream.close()
        handlers.WebSocketHandler.broadcast("message", http_server.io_loop)

    http_server.run_sync(run)


def test_ws_broadcast_to_client_without_ws_connection_present(
    http_server: TornadoServer,
) -> None:
    async def run() -> None:
        await ws_connect(http_server)
        # Tornado checks for ws_connection and raises WebSocketClosedError
        # if it is missing, this test case simulates winning a race were
        # this has happened but we have not yet been removed from clients.
        for client in handlers.WebSocketHandler.clients:
            client.ws_connection = None
        handlers.WebSocketHandler.broadcast("message", http_server.io_loop)

    http_server.run_sync(run)


def test_ws_good_origin(http_server: TornadoServer) -> None:
    async def run() -> None:
        headers = {"Origin": "http://localhost", "Host": "localhost"}
        conn = await ws_connect(http_server, headers=headers)
        assert conn

    http_server.run_sync(run)


def test_ws_bad_origin(http_server: TornadoServer) -> None:
    async def run() -> None:
        headers = {"Origin": "http://foobar", "Host": "localhost"}
        with pytest.raises(tornado.httpclient.HTTPClientError) as exc_info:
            _ = await ws_connect(http_server, headers=headers)
        assert exc_info.value.code == 403

    http_server.run_sync(run)


@pytest.fixture
def headers() -> HTTPHeaders:
    return HTTPHeaders({"Host": "localhost:6680"})


def assert_extra_response_headers(headers: Mapping[str, str]) -> None:
    assert headers["Cache-Control"] == "no-cache"
    assert headers["X-Mopidy-Version"] == get_version()
    assert headers["Accept"] == "application/json"
    assert headers["Content-Type"] == "application/json; utf-8"


def get_cors_response_headers(
    headers: Mapping[str, str],
) -> Iterator[tuple[str, str | None]]:
    yield (
        "Access-Control-Allow-Origin",
        headers.get("Origin"),
    )
    yield (
        "Access-Control-Allow-Headers",
        "Content-Type",
    )


def get_preflight_response_headers(
    headers: Mapping[str, str],
) -> Iterator[tuple[str, str | None]]:
    yield from get_cors_response_headers(headers)
    yield (
        "Access-Control-Max-Age",
        "7200",
    )


@pytest.mark.parametrize(
    "http_config",
    [{"csrf_protection": True}, {"csrf_protection": False}],
)
def test_rpc_head(http_server: TornadoServer) -> None:
    response = http_server.fetch("/mopidy/rpc", method="HEAD")

    assert response.code == 200
    assert_extra_response_headers(response.headers)


def test_rpc_options_sets_cors_headers(
    http_server: TornadoServer, headers: HTTPHeaders
) -> None:
    headers.update({"Origin": "http://localhost:6680"})
    response = http_server.fetch("/mopidy/rpc", method="OPTIONS", headers=headers)

    assert response.code == 204
    for k, v in get_preflight_response_headers(headers):
        assert response.headers[k] == v


def test_rpc_options_bad_origin_forbidden(
    http_server: TornadoServer, headers: HTTPHeaders
) -> None:
    headers.update({"Origin": "http://foo:6680"})
    response = http_server.fetch("/mopidy/rpc", method="OPTIONS", headers=headers)

    assert response.code == 403
    assert response.reason == "Access denied for origin http://foo:6680"
    for k, _ in get_preflight_response_headers(headers):
        assert k not in response.headers


def test_rpc_options_no_origin_forbidden(
    http_server: TornadoServer, headers: HTTPHeaders
) -> None:
    response = http_server.fetch("/mopidy/rpc", method="OPTIONS", headers=headers)

    assert response.code == 403
    assert response.reason == "Access denied for origin None"
    for k, _ in get_preflight_response_headers(headers):
        assert k not in response.headers


def test_rpc_post_no_content_type_unsupported(
    http_server: TornadoServer, headers: HTTPHeaders
) -> None:
    response = http_server.fetch(
        "/mopidy/rpc", method="POST", body="hi", headers=headers
    )

    assert response.code == 415
    for k, _ in get_preflight_response_headers(headers):
        assert k not in response.headers


def test_rpc_post_wrong_content_type_unsupported(
    http_server: TornadoServer, headers: HTTPHeaders
) -> None:
    headers.update({"Content-Type": "application/cats"})
    response = http_server.fetch(
        "/mopidy/rpc", method="POST", body="hi", headers=headers
    )

    assert response.code == 415
    assert response.reason == "Content-Type must be application/json"
    for k, _ in get_preflight_response_headers(headers):
        assert k not in response.headers


def test_rpc_post_no_origin_ok_but_doesnt_set_cors_headers(
    http_server: TornadoServer, headers: HTTPHeaders
) -> None:
    headers.update({"Content-Type": "application/json"})
    response = http_server.fetch(
        "/mopidy/rpc", method="POST", body="hi", headers=headers
    )

    assert response.code == 200
    for k, _ in get_preflight_response_headers(headers):
        assert k not in response.headers


def test_rpc_post_with_origin_ok_sets_cors_headers(
    http_server: TornadoServer, headers: HTTPHeaders
) -> None:
    headers.update(
        {"Content-Type": "application/json", "Origin": "http://foobar:6680"},
    )
    response = http_server.fetch(
        "/mopidy/rpc", method="POST", body="hi", headers=headers
    )

    assert response.code == 200
    assert_extra_response_headers(response.headers)
    for k, v in get_cors_response_headers(headers):
        assert response.headers[k] == v
    assert "Access-Control-Max-Age" not in response.headers


@pytest.mark.parametrize("http_config", [{"csrf_protection": False}])
def test_rpc_no_csrf_options_no_origin_success(
    http_server: TornadoServer, headers: HTTPHeaders
) -> None:
    response = http_server.fetch("/mopidy/rpc", method="OPTIONS", headers=headers)

    assert response.code == 204


@pytest.mark.parametrize("http_config", [{"csrf_protection": False}])
def test_rpc_no_csrf_post_no_content_type_ok(
    http_server: TornadoServer, headers: HTTPHeaders
) -> None:
    response = http_server.fetch(
        "/mopidy/rpc",
        method="POST",
        body="hi",
        headers=headers,
    )

    assert response.code == 200
    for k, _ in get_preflight_response_headers(headers):
        assert k not in response.headers


@pytest.fixture
def allowed() -> set[str]:
    return set()


def test_check_origin_missing_origin_blocked(
    headers: HTTPHeaders, allowed: set[str]
) -> None:
    assert not handlers.check_origin(None, headers, allowed)


def test_check_origin_empty_origin_allowed(
    headers: HTTPHeaders, allowed: set[str]
) -> None:
    assert handlers.check_origin("", headers, allowed)


def test_check_origin_chrome_file_origin_allowed(
    headers: HTTPHeaders, allowed: set[str]
) -> None:
    assert handlers.check_origin("file://", headers, allowed)


def test_check_origin_firefox_null_origin_allowed(
    headers: HTTPHeaders, allowed: set[str]
) -> None:
    assert handlers.check_origin("null", headers, allowed)


def test_check_origin_same_host_origin_allowed(
    headers: HTTPHeaders, allowed: set[str]
) -> None:
    assert handlers.check_origin("http://localhost:6680", headers, allowed)


def test_check_origin_different_host_origin_blocked(
    headers: HTTPHeaders, allowed: set[str]
) -> None:
    assert not handlers.check_origin("http://other:6680", headers, allowed)


def test_check_origin_different_port_blocked(
    headers: HTTPHeaders, allowed: set[str]
) -> None:
    assert not handlers.check_origin("http://localhost:80", headers, allowed)


def test_check_origin_extra_origin_allowed(
    headers: HTTPHeaders, allowed: set[str]
) -> None:
    allowed.add("other:6680")
    assert handlers.check_origin("http://other:6680", headers, allowed)
