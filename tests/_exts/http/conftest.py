"""Fixtures for testing Tornado applications and the HTTP frontend with pytest.

This does the same as tornado.testing.AsyncHTTPTestCase, without unittest.
"""

import asyncio
from collections.abc import Awaitable, Callable, Iterator
from pathlib import Path
from typing import Any, cast
from unittest import mock

import pytest
import tornado.escape
import tornado.httpclient
import tornado.httpserver
import tornado.ioloop
import tornado.testing
import tornado.web
import tornado.wsgi

from mopidy import ext
from mopidy._exts.http import handlers
from mopidy._exts.http.server import HttpServer
from mopidy._exts.http.types import HttpApp, HttpStatic, RequestRule
from mopidy._lib.version import get_version
from mopidy.config import Config


class TornadoServer:
    """A Tornado application served on an unused port, with its own IOLoop."""

    def __init__(self, app: tornado.web.Application) -> None:
        self.io_loop = tornado.ioloop.IOLoop(make_current=False)
        asyncio.set_event_loop(self.io_loop.asyncio_loop)
        sock, self.port = tornado.testing.bind_unused_port()
        self.http_client = tornado.httpclient.AsyncHTTPClient()
        self.http_server = tornado.httpserver.HTTPServer(app)
        self.http_server.add_sockets([sock])

    def get_url(self, path: str) -> str:
        return f"http://127.0.0.1:{self.port}{path}"

    def run_sync(self, func: Callable[[], Awaitable[Any]]) -> Any:
        """Run a coroutine on the server's IOLoop and return its result."""
        return self.io_loop.run_sync(
            func,
            timeout=tornado.testing.get_async_test_timeout(),
        )

    def fetch(
        self,
        path: str,
        *,
        raise_error: bool = False,
        **kwargs: Any,
    ) -> tornado.httpclient.HTTPResponse:
        """Fetch a path from the server and return the response."""
        return self.run_sync(
            lambda: self.http_client.fetch(
                self.get_url(path),
                raise_error=raise_error,
                **kwargs,
            ),
        )

    def close(self) -> None:
        self.http_server.stop()
        self.run_sync(self.http_server.close_all_connections)
        self.http_client.close()
        # Cancel tasks that are still pending, so they do not warn later.
        tasks = [
            task
            for task in asyncio.all_tasks(self.io_loop.asyncio_loop)
            if not task.done()
        ]
        for task in tasks:
            task.cancel()
        if tasks:
            self.run_sync(lambda: asyncio.wait(tasks))
        asyncio.set_event_loop(None)
        self.io_loop.close(all_fds=True)


@pytest.fixture
def tornado_server() -> Iterator[Callable[[tornado.web.Application], TornadoServer]]:
    """Factory that serves a Tornado application for the duration of a test."""
    servers: list[TornadoServer] = []

    def start(app: tornado.web.Application) -> TornadoServer:
        server = TornadoServer(app)
        servers.append(server)
        return server

    yield start

    for server in reversed(servers):
        server.close()


def hello_app_factory(config: Any, core: Any) -> list[RequestRule]:
    class MainHandler(tornado.web.RequestHandler):
        def get(self) -> Awaitable[None] | None:
            self.write("Hello from testapp")

    return [("/", MainHandler, {})]


def wsgi_app_factory(config: Any, core: Any) -> list[RequestRule]:
    def wsgi_app(environ: Any, start_response: Any) -> list[bytes]:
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


def cookie_secret_app_factory(config: Any, core: Any) -> list[RequestRule]:
    class BaseHandler(tornado.web.RequestHandler):
        def get_current_user(self) -> bytes | None:
            return self.get_secure_cookie("user")

    class LoginHandler(BaseHandler):
        def get(self) -> Awaitable[None] | None:
            self.write("This is a login form")

        def post(self) -> Awaitable[None] | None:
            self.set_secure_cookie("user", self.get_argument("name"))
            self.write("Logged in")

    class MainHandler(BaseHandler):
        def get(self) -> Awaitable[None] | None:
            if not self.current_user:
                self.write("Unknown user...")
                return

            name = tornado.escape.xhtml_escape(self.current_user)
            self.write("Hello, " + name)

    return [("/", MainHandler, {}), ("/login", LoginHandler, {})]


@pytest.fixture
def http_config() -> dict[str, Any]:
    """Config values to change from the defaults in `http_server`.

    Override this with `@pytest.mark.parametrize("http_config", [{...}])`.
    """
    return {}


@pytest.fixture
def http_server(
    tornado_server: Callable[[tornado.web.Application], TornadoServer],
    http_config: dict[str, Any],
    tmp_path: Path,
) -> TornadoServer:
    """The HTTP frontend's app, served for the duration of a test.

    The app is built from registry entries, the same way the HTTP frontend
    builds it. It has these apps:

    - `mopidy`: Mopidy's own app.
    - `testapp`: A Tornado app.
    - `wsgi`: A Tornado app that wraps a WSGI app.
    - `cookie_secret`: A Tornado app with a login that uses secure cookies.
    - `teststatic`: Static files, with an `index.html` and a `file.txt`.
    """
    static_dir = tmp_path / "static"
    static_dir.mkdir()
    (static_dir / "index.html").write_text("<h1>Hello</h1>")
    (static_dir / "file.txt").write_text("Hello")

    registry = ext.Registry()
    registry.add("http:app", {"name": "testapp", "factory": hello_app_factory})
    registry.add("http:app", {"name": "wsgi", "factory": wsgi_app_factory})
    registry.add(
        "http:app",
        {"name": "cookie_secret", "factory": cookie_secret_app_factory},
    )
    registry.add("http:static", {"name": "teststatic", "path": static_dir})

    apps = cast(list[HttpApp], registry["http:app"])
    statics = cast(list[HttpStatic], registry["http:static"])
    # Added last, as in Extension.setup(), so the client list sees the rest.
    registry.add(
        "http:app",
        {
            "name": "mopidy",
            "factory": handlers.make_mopidy_app_factory(apps=apps, statics=statics),
        },
    )

    config = {
        "core": {"data_dir": tmp_path},
        "http": {
            "hostname": "127.0.0.1",
            "port": 6680,
            "zeroconf": "",
            "allowed_origins": frozenset(),
            "csrf_protection": True,
            "default_app": "mopidy",
            **http_config,
        },
    }
    core = mock.Mock()
    core.get_version.return_value = get_version()

    server = HttpServer(
        config=Config(config),
        core=core,
        sockets=[],
        apps=apps,
        statics=statics,
    )
    return tornado_server(server.make_app())
