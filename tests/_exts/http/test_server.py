import urllib
from pathlib import Path
from unittest import mock

import pytest
import tornado.escape
import tornado.web
import tornado.wsgi

from mopidy._exts.http import actor
from mopidy._lib.version import get_version


def start_mopidy_server(http_server, **http_config):
    core = mock.Mock()
    core.get_version = mock.MagicMock(name="get_version")
    core.get_version.return_value = get_version()

    return http_server(
        [
            ("http:app", {"name": "testapp", "factory": lambda config, core: []}),
            ("http:static", {"name": "teststatic", "path": Path(__file__).parent}),
        ],
        core=core,
        **http_config,
    )


@pytest.fixture
def mopidy_server(http_server):
    return start_mopidy_server(http_server)


def test_root_should_redirect_to_mopidy_app(mopidy_server):
    response = mopidy_server.fetch("/", method="GET", follow_redirects=False)

    assert response.code == 302
    assert response.headers["Location"] == "/mopidy/"


def test_mopidy_app_should_return_index(mopidy_server):
    response = mopidy_server.fetch("/mopidy/", method="GET")
    body = response.body.decode()

    assert "This web server is a part of the Mopidy music server." in body
    assert "testapp" in body
    assert "teststatic" in body
    assert response.headers["X-Mopidy-Version"] == get_version()
    assert response.headers["Cache-Control"] == "no-cache"


def test_mopidy_app_without_slash_should_redirect(mopidy_server):
    response = mopidy_server.fetch("/mopidy", method="GET", follow_redirects=False)

    assert response.code == 301
    assert response.headers["Location"] == "/mopidy/"


def test_mopidy_app_should_return_static_files(mopidy_server):
    response = mopidy_server.fetch("/mopidy/mopidy.css", method="GET")

    assert "html {" in response.body.decode()
    assert response.headers["X-Mopidy-Version"] == get_version()
    assert response.headers["Cache-Control"] == "no-cache"


def test_ws_should_return_ws(mopidy_server):
    response = mopidy_server.fetch("/mopidy/ws", method="GET")

    assert response.body.decode() == 'Can "Upgrade" only to "WebSocket".'


def test_ws_should_return_ws_old(mopidy_server):
    response = mopidy_server.fetch("/mopidy/ws/", method="GET")

    assert response.body.decode() == 'Can "Upgrade" only to "WebSocket".'


def test_rpc_should_return_rpc_error(mopidy_server):
    cmd = tornado.escape.json_encode({"action": "get_version"})

    response = mopidy_server.fetch(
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


def test_rpc_should_return_parse_error(mopidy_server):
    cmd = "{[[[]}"

    response = mopidy_server.fetch(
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


def test_rpc_should_return_mopidy_version(mopidy_server):
    cmd = tornado.escape.json_encode(
        {
            "method": "core.get_version",
            "params": [],
            "jsonrpc": "2.0",
            "id": 1,
        },
    )

    response = mopidy_server.fetch(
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


@pytest.fixture
def mopidy_server_no_csrf(http_server):
    return start_mopidy_server(http_server, csrf_protection=False)


def get_cmd():
    return tornado.escape.json_encode(
        {
            "method": "core.get_version",
            "params": [],
            "jsonrpc": "2.0",
            "id": 1,
        },
    )


def test_rpc_no_csrf_should_ignore_incorrect_content_type(mopidy_server_no_csrf):
    response = mopidy_server_no_csrf.fetch(
        "/mopidy/rpc",
        method="POST",
        body=get_cmd(),
        headers={"Content-Type": "text/plain"},
    )

    assert response.code == 200


def test_rpc_no_csrf_should_ignore_missing_content_type(mopidy_server_no_csrf):
    response = mopidy_server_no_csrf.fetch(
        "/mopidy/rpc",
        method="POST",
        body=get_cmd(),
        headers={},
    )

    assert response.code == 200


def test_rpc_no_csrf_different_origin_returns_allowed(mopidy_server_no_csrf):
    response = mopidy_server_no_csrf.fetch(
        "/mopidy/rpc",
        method="OPTIONS",
        headers={"Host": "me:6680", "Origin": "http://evil:666"},
    )

    assert response.code == 204


def test_rpc_no_csrf_should_not_return_cors_headers(mopidy_server_no_csrf):
    response = mopidy_server_no_csrf.fetch(
        "/mopidy/rpc",
        method="OPTIONS",
        headers={"Host": "me:6680", "Origin": "http://me:6680"},
    )

    assert "Access-Control-Allow-Origin" not in response.headers
    assert "Access-Control-Allow-Headers" not in response.headers
    assert "Access-Control-Max-Age" not in response.headers


@pytest.fixture
def static_files_server(http_server):
    return http_server(
        [("http:static", {"name": "static", "path": Path(__file__).parent})],
        default_app="static",
    )


def test_static_files_without_slash_should_redirect(static_files_server):
    response = static_files_server.fetch(
        "/static",
        method="GET",
        follow_redirects=False,
    )

    assert response.code == 301
    assert response.headers["Location"] == "/static/"


def test_static_files_can_serve_static_files(static_files_server):
    response = static_files_server.fetch("/static/test_server.py", method="GET")

    assert response.code == 200
    assert response.headers["X-Mopidy-Version"] == get_version()
    assert response.headers["Cache-Control"] == "no-cache"


def wsgi_app_factory(config, core):
    def wsgi_app(environ, start_response):
        status = "200 OK"
        response_headers = [("Content-type", "text/plain")]
        start_response(status, response_headers)
        return [b"Hello, world!\n"]

    return [
        (
            "(.*)",
            tornado.web.FallbackHandler,
            {"fallback": tornado.wsgi.WSGIContainer(wsgi_app)},
        ),
    ]


@pytest.fixture
def wsgi_server(http_server):
    return http_server(
        [("http:app", {"name": "wsgi", "factory": wsgi_app_factory})],
        default_app="wsgi",
    )


def test_wsgi_without_slash_should_redirect(wsgi_server):
    response = wsgi_server.fetch("/wsgi", method="GET", follow_redirects=False)

    assert response.code == 301
    assert response.headers["Location"] == "/wsgi/"


def test_wsgi_can_wrap_wsgi_apps(wsgi_server):
    response = wsgi_server.fetch("/wsgi/", method="GET")

    assert response.code == 200
    assert "Hello, world!" in response.body.decode()


def default_webapp_factory(config, core):
    class MainHandler(tornado.web.RequestHandler):
        def get(self):
            self.write("Hello from default webapp")

    return [("/", MainHandler, {})]


@pytest.fixture
def default_app_server(http_server):
    return http_server(
        [("http:app", {"name": "default_app", "factory": default_webapp_factory})],
        default_app="default_app",
    )


def test_default_app_should_redirect_to_default_app(default_app_server):
    response = default_app_server.fetch("/", method="GET", follow_redirects=False)

    assert response.code == 302
    assert response.headers["Location"] == "/default_app/"

    response = default_app_server.fetch(
        "/default_app/",
        method="GET",
        follow_redirects=True,
    )

    assert response.code == 200
    assert "Hello from default webapp" in response.body.decode()


@pytest.fixture
def static_default_app_server(http_server):
    return http_server(
        [("http:static", {"name": "default_app", "path": Path(__file__).parent})],
        default_app="default_app",
    )


def test_static_default_app_should_redirect_to_default_app(
    static_default_app_server,
):
    response = static_default_app_server.fetch(
        "/",
        method="GET",
        follow_redirects=False,
    )

    assert response.code == 302
    assert response.headers["Location"] == "/default_app/"


@pytest.fixture
def invalid_default_app_server(http_server):
    return start_mopidy_server(http_server, default_app="invalid_webclient")


def test_invalid_default_app_should_redirect_to_clients_list(
    invalid_default_app_server,
):
    response = invalid_default_app_server.fetch(
        "/",
        method="GET",
        follow_redirects=False,
    )

    assert response.code == 302
    assert response.headers["Location"] == "/mopidy/"

    response = invalid_default_app_server.fetch("/", method="GET")
    body = response.body.decode()

    assert "This web server is a part of the Mopidy music server." in body

    assert "testapp" in body
    assert "teststatic" in body
    assert response.headers["X-Mopidy-Version"] == get_version()
    assert response.headers["Cache-Control"] == "no-cache"


def cookie_secret_app_factory(config, core):
    class BaseHandler(tornado.web.RequestHandler):
        def get_current_user(self):
            return self.get_secure_cookie("user")

    class LoginHandler(BaseHandler):
        def get(self):
            self.write("This is a login form")

        def post(self):
            self.set_secure_cookie("user", self.get_argument("name"))
            self.write("Logged in")

    class MainHandler(BaseHandler):
        def get(self):
            if not self.current_user:
                self.write("Unknown user...")
                return

            name = tornado.escape.xhtml_escape(self.current_user)
            self.write("Hello, " + name)

    return [("/", MainHandler, {}), ("/login", LoginHandler, {})]


@pytest.fixture
def secure_cookie_server(http_server):
    return http_server(
        [("http:app", {"name": "cookie_secret", "factory": cookie_secret_app_factory})],
    )


def test_secure_cookie_main_access_without_login(secure_cookie_server):
    response = secure_cookie_server.fetch("/cookie_secret", method="GET")

    assert response.code == 200
    assert "Unknown user..." in response.body.decode()


def test_secure_cookie_accessing_login_form_get(secure_cookie_server):
    response = secure_cookie_server.fetch("/cookie_secret/login", method="GET")

    assert response.code == 200
    assert "This is a login form" in response.body.decode()


def test_secure_cookie_login(secure_cookie_server):
    post_data = {"name": "theuser"}
    body = urllib.parse.urlencode(post_data)

    response = secure_cookie_server.fetch(
        "/cookie_secret/login",
        method="POST",
        body=body,
    )

    assert response.code == 200
    assert "Logged in" in response.body.decode()


def test_get_secure_cookie(tmp_path):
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

    http_server = actor.HttpServer(
        config=config,
        core=core,
        sockets=[],
        apps=[],
        statics=[],
        asgis=[],
    )

    # first secret, generating
    secret_1 = http_server._get_cookie_secret()

    assert isinstance(secret_1, str)
    assert secret_1 != ""
    assert len(secret_1) == 64

    # second secret, from file
    secret_2 = http_server._get_cookie_secret()
    assert secret_1 == secret_2
