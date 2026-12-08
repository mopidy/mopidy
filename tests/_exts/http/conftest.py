"""Fixtures for testing Tornado applications and the HTTP frontend with pytest.

This does the same as tornado.testing.AsyncHTTPTestCase, without unittest.
"""

import asyncio
from collections.abc import Awaitable, Callable, Iterable, Iterator
from pathlib import Path
from typing import Any, cast
from unittest import mock

import pytest
import tornado.httpclient
import tornado.httpserver
import tornado.ioloop
import tornado.testing
import tornado.web

from mopidy import ext
from mopidy._exts.http import actor, handlers
from mopidy._exts.http.types import HttpApp, HttpAsgi, HttpStatic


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


type HttpServerFactory = Callable[..., TornadoServer]


@pytest.fixture
def http_server(
    tornado_server: Callable[[tornado.web.Application], TornadoServer],
    tmp_path: Path,
) -> HttpServerFactory:
    """Factory that serves the HTTP frontend's app for the duration of a test.

    The app is built from registry entries, like `("http:app", {...})`, the
    same way the HTTP frontend builds it, including the `mopidy` app.
    """

    def start(
        entries: Iterable[tuple[str, dict[str, Any]]] = (),
        *,
        core: Any = None,
        **http_config: Any,
    ) -> TornadoServer:
        registry = ext.Registry()
        for name, entry in entries:
            registry.add(name, entry)
        apps = cast(list[HttpApp], registry["http:app"])
        statics = cast(list[HttpStatic], registry["http:static"])
        asgis = cast(list[HttpAsgi], registry["http:asgi"])
        # Added last, as in Extension.setup(), so the client list sees the rest.
        apps.append(
            {
                "name": "mopidy",
                "factory": handlers.make_mopidy_app_factory(
                    apps=apps,
                    statics=statics,
                    asgis=asgis,
                ),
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
        server = actor.HttpServer(
            config=cast(Any, config),
            core=core or mock.Mock(),
            sockets=[],
            apps=apps,
            statics=statics,
            asgis=asgis,
        )
        return tornado_server(server.make_app())

    return start
