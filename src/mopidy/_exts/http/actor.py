from __future__ import annotations

import logging
from typing import TYPE_CHECKING, ClassVar, cast, override

import pykka
import tornado.ioloop
import tornado.netutil
from pydantic import TypeAdapter

from mopidy import exceptions, zeroconf
from mopidy.core import CoreEvent, CoreEventData, CoreListener

from . import Extension, handlers, network
from .server import HttpServer
from .types import HttpConfig

if TYPE_CHECKING:
    from mopidy.config import Config
    from mopidy.core import CoreProxy

    from .types import HttpApp, HttpStatic


logger = logging.getLogger(__name__)


CoreEventTypeAdapter = TypeAdapter(dict[str, CoreEventData])


class HttpFrontend(pykka.ThreadingActor, CoreListener):
    apps: ClassVar[list[HttpApp]] = []
    statics: ClassVar[list[HttpStatic]] = []

    def __init__(self, config: Config, core: CoreProxy) -> None:
        super().__init__()

        http_config = cast(HttpConfig, config[Extension.ext_name])
        self.hostname = network.format_hostname(http_config["hostname"])
        self.port = http_config["port"]
        tornado_hostname = http_config["hostname"]
        if tornado_hostname == "::":
            tornado_hostname = None

        try:
            logger.debug("Starting HTTP server")
            sockets = network.get_systemd_sockets() or tornado.netutil.bind_sockets(
                self.port, tornado_hostname
            )
            self.server = HttpServer(
                config=config,
                core=core,
                sockets=sockets,
                apps=self.apps,
                statics=self.statics,
            )
        except OSError as exc:
            msg = "HTTP server startup failed."
            raise exceptions.FrontendError(msg) from exc

        self.zeroconf_name = http_config["zeroconf"]
        self.zeroconf_http = None
        self.zeroconf_mopidy_http = None

    @override
    def on_start(self) -> None:
        logger.info("HTTP server running at [%s]:%s", self.hostname, self.port)
        self.server.start()

        if self.zeroconf_name:
            self.zeroconf_http = zeroconf.Zeroconf(
                name=self.zeroconf_name,
                stype="_http._tcp",
                port=self.port,
            )
            self.zeroconf_mopidy_http = zeroconf.Zeroconf(
                name=self.zeroconf_name,
                stype="_mopidy-http._tcp",
                port=self.port,
            )
            self.zeroconf_http.publish()
            self.zeroconf_mopidy_http.publish()

    @override
    def on_stop(self) -> None:
        if self.zeroconf_http:
            self.zeroconf_http.unpublish()
        if self.zeroconf_mopidy_http:
            self.zeroconf_mopidy_http.unpublish()

        self.server.stop()

    @override
    def on_event(
        self,
        event: CoreEvent,
        **data: CoreEventData,
    ) -> None:
        if not self.server.io_loop:
            return
        on_event(event, self.server.io_loop, **data)


def on_event(
    name: CoreEvent,
    io_loop: tornado.ioloop.IOLoop,
    **data: CoreEventData,
) -> None:
    event = data
    event["event"] = name
    message = CoreEventTypeAdapter.dump_json(event)
    handlers.WebSocketHandler.broadcast(message, io_loop)
