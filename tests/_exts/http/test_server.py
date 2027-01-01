import urllib.parse
from pathlib import Path
from unittest import mock

import pytest
import tornado.escape

from mopidy._exts.http.server import HttpServer
from mopidy._lib.version import get_version
from mopidy.config import Config
from tests._exts.http.conftest import TornadoServer


def test_root_should_redirect_to_mopidy_app(http_server: TornadoServer) -> None:
    response = http_server.fetch("/", method="GET", follow_redirects=False)

    assert response.code == 302
    assert response.headers["Location"] == "/mopidy/"


def test_mopidy_app_should_return_index(http_server: TornadoServer) -> None:
    response = http_server.fetch("/mopidy/", method="GET")
    body = response.body.decode()

    assert "This web server is a part of the Mopidy music server." in body
    assert "testapp" in body
    assert "teststatic" in body
    assert response.headers["X-Mopidy-Version"] == get_version()
    assert response.headers["Cache-Control"] == "no-cache"


def test_mopidy_app_without_slash_should_redirect(http_server: TornadoServer) -> None:
    response = http_server.fetch("/mopidy", method="GET", follow_redirects=False)

    assert response.code == 301
    assert response.headers["Location"] == "/mopidy/"


def test_mopidy_app_should_return_static_files(http_server: TornadoServer) -> None:
    response = http_server.fetch("/mopidy/mopidy.css", method="GET")

    assert "html {" in response.body.decode()
    assert response.headers["X-Mopidy-Version"] == get_version()
    assert response.headers["Cache-Control"] == "no-cache"


def test_ws_should_return_ws(http_server: TornadoServer) -> None:
    response = http_server.fetch("/mopidy/ws", method="GET")

    assert response.body.decode() == 'Can "Upgrade" only to "WebSocket".'


def test_ws_should_return_ws_old(http_server: TornadoServer) -> None:
    response = http_server.fetch("/mopidy/ws/", method="GET")

    assert response.body.decode() == 'Can "Upgrade" only to "WebSocket".'


def test_rpc_should_return_rpc_error(http_server: TornadoServer) -> None:
    cmd = tornado.escape.json_encode({"action": "get_version"})

    response = http_server.fetch(
        "/mopidy/rpc",
        method="POST",
        body=cmd,
        headers={"Content-Type": "application/json"},
    )

    assert tornado.escape.json_decode(response.body) == {
        "jsonrpc": "2.0",
        "id": None,
        "error": {
            "message": "Invalid Request",
            "code": (-32600),
            "data": "'jsonrpc' member must be included",
        },
    }


def test_rpc_should_return_parse_error(http_server: TornadoServer) -> None:
    cmd = "{[[[]}"

    response = http_server.fetch(
        "/mopidy/rpc",
        method="POST",
        body=cmd,
        headers={"Content-Type": "application/json"},
    )

    assert tornado.escape.json_decode(response.body) == {
        "jsonrpc": "2.0",
        "id": None,
        "error": {
            "message": "Parse error",
            "code": (-32700),
            "data": None,
        },
    }


def test_rpc_should_return_mopidy_version(http_server: TornadoServer) -> None:
    cmd = tornado.escape.json_encode(
        {
            "method": "core.get_version",
            "params": [],
            "jsonrpc": "2.0",
            "id": 1,
        },
    )

    response = http_server.fetch(
        "/mopidy/rpc",
        method="POST",
        body=cmd,
        headers={"Content-Type": "application/json"},
    )

    assert tornado.escape.json_decode(response.body) == {
        "jsonrpc": "2.0",
        "id": 1,
        "result": get_version(),
    }


def get_cmd() -> str:
    return tornado.escape.json_encode(
        {
            "method": "core.get_version",
            "params": [],
            "jsonrpc": "2.0",
            "id": 1,
        },
    )


@pytest.mark.parametrize("http_config", [{"csrf_protection": False}])
def test_rpc_no_csrf_should_ignore_incorrect_content_type(
    http_server: TornadoServer,
) -> None:
    response = http_server.fetch(
        "/mopidy/rpc",
        method="POST",
        body=get_cmd(),
        headers={"Content-Type": "text/plain"},
    )

    assert response.code == 200


@pytest.mark.parametrize("http_config", [{"csrf_protection": False}])
def test_rpc_no_csrf_should_ignore_missing_content_type(
    http_server: TornadoServer,
) -> None:
    response = http_server.fetch(
        "/mopidy/rpc",
        method="POST",
        body=get_cmd(),
        headers={},
    )

    assert response.code == 200


@pytest.mark.parametrize("http_config", [{"csrf_protection": False}])
def test_rpc_no_csrf_different_origin_returns_allowed(
    http_server: TornadoServer,
) -> None:
    response = http_server.fetch(
        "/mopidy/rpc",
        method="OPTIONS",
        headers={"Host": "me:6680", "Origin": "http://evil:666"},
    )

    assert response.code == 204


@pytest.mark.parametrize("http_config", [{"csrf_protection": False}])
def test_rpc_no_csrf_should_not_return_cors_headers(http_server: TornadoServer) -> None:
    response = http_server.fetch(
        "/mopidy/rpc",
        method="OPTIONS",
        headers={"Host": "me:6680", "Origin": "http://me:6680"},
    )

    assert "Access-Control-Allow-Origin" not in response.headers
    assert "Access-Control-Allow-Headers" not in response.headers
    assert "Access-Control-Max-Age" not in response.headers


def test_static_files_without_slash_should_redirect(http_server: TornadoServer) -> None:
    response = http_server.fetch(
        "/teststatic",
        method="GET",
        follow_redirects=False,
    )

    assert response.code == 301
    assert response.headers["Location"] == "/teststatic/"


def test_static_files_can_serve_static_files(http_server: TornadoServer) -> None:
    response = http_server.fetch("/teststatic/file.txt", method="GET")

    assert response.code == 200
    assert response.headers["X-Mopidy-Version"] == get_version()
    assert response.headers["Cache-Control"] == "no-cache"


def test_wsgi_without_slash_should_redirect(http_server: TornadoServer) -> None:
    response = http_server.fetch("/wsgi", method="GET", follow_redirects=False)

    assert response.code == 301
    assert response.headers["Location"] == "/wsgi/"


def test_wsgi_can_wrap_wsgi_apps(http_server: TornadoServer) -> None:
    response = http_server.fetch("/wsgi/", method="GET")

    assert response.code == 200
    assert "Hello, world!" in response.body.decode()


@pytest.mark.parametrize("http_config", [{"default_app": "testapp"}])
def test_default_app_should_redirect_to_default_app(http_server: TornadoServer) -> None:
    response = http_server.fetch("/", method="GET", follow_redirects=False)

    assert response.code == 302
    assert response.headers["Location"] == "/testapp/"

    response = http_server.fetch(
        "/testapp/",
        method="GET",
        follow_redirects=True,
    )

    assert response.code == 200
    assert "Hello from testapp" in response.body.decode()


@pytest.mark.parametrize("http_config", [{"default_app": "teststatic"}])
def test_static_default_app_should_redirect_to_default_app(
    http_server: TornadoServer,
) -> None:
    response = http_server.fetch(
        "/",
        method="GET",
        follow_redirects=False,
    )

    assert response.code == 302
    assert response.headers["Location"] == "/teststatic/"


@pytest.mark.parametrize("http_config", [{"default_app": "invalid_webclient"}])
def test_invalid_default_app_should_redirect_to_clients_list(
    http_server: TornadoServer,
) -> None:
    response = http_server.fetch(
        "/",
        method="GET",
        follow_redirects=False,
    )

    assert response.code == 302
    assert response.headers["Location"] == "/mopidy/"

    response = http_server.fetch("/", method="GET")
    body = response.body.decode()

    assert "This web server is a part of the Mopidy music server." in body

    assert "testapp" in body
    assert "teststatic" in body
    assert response.headers["X-Mopidy-Version"] == get_version()
    assert response.headers["Cache-Control"] == "no-cache"


def test_secure_cookie_main_access_without_login(http_server: TornadoServer) -> None:
    response = http_server.fetch("/cookie_secret", method="GET")

    assert response.code == 200
    assert "Unknown user..." in response.body.decode()


def test_secure_cookie_accessing_login_form_get(http_server: TornadoServer) -> None:
    response = http_server.fetch("/cookie_secret/login", method="GET")

    assert response.code == 200
    assert "This is a login form" in response.body.decode()


def test_secure_cookie_login(http_server: TornadoServer) -> None:
    post_data = {"name": "theuser"}
    body = urllib.parse.urlencode(post_data)

    response = http_server.fetch(
        "/cookie_secret/login",
        method="POST",
        body=body,
    )

    assert response.code == 200
    assert "Logged in" in response.body.decode()


def test_get_secure_cookie(tmp_path: Path) -> None:
    config = {
        "http": {
            "hostname": "127.0.0.1",
            "port": 6680,
            "zeroconf": "",
            "default_app": "mopidy",
        },
        "core": {"data_dir": tmp_path},
    }
    core = mock.Mock()

    http_server = HttpServer(
        config=Config(config),
        core=core,
        sockets=[],
        apps=[],
        statics=[],
    )

    # first secret, generating
    secret_1 = http_server._get_cookie_secret()

    assert isinstance(secret_1, str)
    assert secret_1 != ""
    assert len(secret_1) == 64

    # second secret, from file
    secret_2 = http_server._get_cookie_secret()
    assert secret_1 == secret_2
