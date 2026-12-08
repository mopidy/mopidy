"""Serve ASGI apps from the HTTP frontend's Tornado server.

This is the only module that knows about both Tornado and ASGI.
"""

from __future__ import annotations

import asyncio
import logging
import re
from typing import TYPE_CHECKING, Any, override
from urllib.parse import unquote

import tornado.web

if TYPE_CHECKING:
    from .types import ASGIApp, ASGIMessage, RequestRule


logger = logging.getLogger(__name__)


def make_rule(name: str, app: ASGIApp) -> RequestRule:
    """Mount an ASGI app below `/<name>/`."""
    root_path = f"/{name}"
    return (
        f"{re.escape(root_path)}/.*",
        HttpHandler,
        {"app": app, "root_path": root_path},
    )


@tornado.web.stream_request_body
class HttpHandler(tornado.web.RequestHandler):
    SUPPORTED_METHODS = ("GET", "HEAD", "POST", "DELETE", "PATCH", "PUT", "OPTIONS")

    app: ASGIApp
    root_path: str

    def initialize(self, app: ASGIApp, root_path: str) -> None:
        self.app = app
        self.root_path = root_path

    @override
    def compute_etag(self) -> None:
        return None  # The app's response is sent as the app wrote it.

    @override
    def prepare(self) -> None:
        loop = asyncio.get_running_loop()
        self.messages: asyncio.Queue[ASGIMessage] = asyncio.Queue()
        self.response_done: asyncio.Future[None] = loop.create_future()
        self.app_task = asyncio.ensure_future(
            self.app(self._make_scope(), self.messages.get, self._send),
        )
        self.app_task.add_done_callback(self._log_late_error)

    @override
    def data_received(self, chunk: bytes) -> None:
        self.messages.put_nowait(
            {"type": "http.request", "body": chunk, "more_body": True},
        )

    async def _handle(self, *_args: str) -> None:
        self.messages.put_nowait(
            {"type": "http.request", "body": b"", "more_body": False},
        )
        await asyncio.wait(
            [self.response_done, self.app_task],
            return_when=asyncio.FIRST_COMPLETED,
        )
        if not self.response_done.done():
            try:
                self.app_task.result()
            except Exception:
                if self._client_is_gone():
                    return
                raise
            msg = "ASGI app returned without completing the response"
            raise RuntimeError(msg)
        # Finish here, never from _send(): Tornado resets the connection if
        # the response is finished while the request body future is pending.
        if not self._finished:
            self.finish()

    get = head = post = delete = patch = put = options = _handle

    @override
    def on_connection_close(self) -> None:
        self.messages.put_nowait({"type": "http.disconnect"})

    @override
    def on_finish(self) -> None:
        # After the response, receive() only ever gives http.disconnect.
        self.messages.put_nowait({"type": "http.disconnect"})

    async def _send(self, message: ASGIMessage) -> None:
        match message["type"]:
            case "http.response.start":
                self.clear()
                for name in ("Content-Type", "Server", "Date"):
                    self.clear_header(name)
                self.set_status(message["status"])
                for name, value in message.get("headers", []):
                    self.add_header(name.decode("latin-1"), value.decode("latin-1"))
            case "http.response.body":
                # Tornado refuses even an empty write on 204 and 304 responses.
                if body := message.get("body", b""):
                    self.write(body)
                if message.get("more_body", False):
                    await self.flush()  # Waits for the client, for backpressure.
                elif not self.response_done.done():
                    self.response_done.set_result(None)

    def _make_scope(self) -> dict[str, Any]:
        request = self.request
        address = getattr(getattr(request.connection, "context", None), "address", None)
        stream = getattr(request.connection, "stream", None)
        sockname = stream.socket.getsockname() if stream and stream.socket else None
        return {
            "type": "http",
            "asgi": {"version": "3.0", "spec_version": "2.4"},
            "http_version": request.version.removeprefix("HTTP/"),
            "method": request.method,
            "scheme": request.protocol,
            "path": unquote(request.path),
            "raw_path": request.path.encode("latin-1"),
            "query_string": request.query.encode("latin-1"),
            "root_path": self.root_path,
            "headers": [
                (name.lower().encode("latin-1"), value.encode("latin-1"))
                for name, value in request.headers.get_all()
            ],
            "client": tuple(address[:2]) if isinstance(address, tuple) else None,
            "server": tuple(sockname[:2]) if isinstance(sockname, tuple) else None,
        }

    def _client_is_gone(self) -> bool:
        connection = self.request.connection
        stream = getattr(connection, "stream", None)
        return stream is None or stream.closed()

    def _log_late_error(self, task: asyncio.Future[None]) -> None:
        if task.cancelled() or not self.response_done.done():
            return  # _handle() deals with errors before the response is done.
        if (exc := task.exception()) is not None and not self._client_is_gone():
            logger.error(
                "ASGI app %s failed after its response",
                self.root_path,
                exc_info=exc,
            )
