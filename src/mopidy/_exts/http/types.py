from __future__ import annotations

from collections.abc import Awaitable, Callable, MutableMapping
from os import PathLike
from typing import TYPE_CHECKING, Any, TypedDict

import tornado.web

if TYPE_CHECKING:
    from mopidy.config import Config
    from mopidy.core import CoreProxy


type RequestRule = (
    tuple[str, type[tornado.web.RequestHandler]]
    | tuple[str, type[tornado.web.RequestHandler], dict[str, Any]]
)


class HttpConfig(TypedDict):
    hostname: str
    port: int
    zeroconf: str | None
    allowed_origins: list[str]
    csrf_protection: bool | None
    default_app: str | None


class HttpApp(TypedDict):
    name: str
    factory: Callable[[Config, CoreProxy], list[RequestRule]]


class HttpStatic(TypedDict):
    name: str
    path: str | PathLike[str]


# A plain ASGI 3 app, so extensions can use any ASGI framework.
type ASGIMessage = MutableMapping[str, Any]
type ASGIReceive = Callable[[], Awaitable[ASGIMessage]]
type ASGISend = Callable[[ASGIMessage], Awaitable[None]]
type ASGIApp = Callable[
    [MutableMapping[str, Any], ASGIReceive, ASGISend],
    Awaitable[None],
]


class HttpAsgi(TypedDict):
    name: str
    factory: Callable[[Config, CoreProxy], ASGIApp]
