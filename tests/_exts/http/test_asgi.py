import asyncio
import logging

import httpx
import pytest
import tornado.web
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response, StreamingResponse
from starlette.routing import Route


async def hello(request: Request) -> JSONResponse:
    return JSONResponse(
        {
            "path": request.url.path,
            "root_path": request.scope["root_path"],
            "url_for": str(request.url_for("hello")),
            "query": request.query_params.get("q"),
        },
    )


async def item(request: Request) -> JSONResponse:
    return JSONResponse({"name": request.path_params["name"]})


async def upload(request: Request) -> JSONResponse:
    sizes = [len(chunk) async for chunk in request.stream() if chunk]
    return JSONResponse({"size": sum(sizes), "parts": len(sizes)})


async def stream(_request: Request) -> StreamingResponse:
    async def parts():
        for i in range(3):
            yield f"part {i}\n"
            await asyncio.sleep(0.02)

    return StreamingResponse(parts(), media_type="text/plain")


async def no_content(_request: Request) -> Response:
    return Response(status_code=204)


starlette_app = Starlette(
    routes=[
        Route("/hello", hello, name="hello"),
        Route("/items/{name}", item),
        Route("/upload", upload, methods=["POST"]),
        Route("/stream", stream),
        Route("/no-content", no_content),
    ],
)


async def scope_app(scope, receive, send):
    """Responds with parts of the scope, and no Content-Type header."""
    body = repr(
        {
            "path": scope["path"],
            "raw_path": scope["raw_path"],
            "root_path": scope["root_path"],
            "spec_version": scope["asgi"]["spec_version"],
        },
    ).encode()
    await send({"type": "http.response.start", "status": 200, "headers": []})
    await send({"type": "http.response.body", "body": body})


def asgi_entry(name, app):
    return ("http:asgi", {"name": name, "factory": lambda config, core: app})


@pytest.fixture
def asgi_server(http_server):
    return http_server(
        [asgi_entry("asgi", starlette_app), asgi_entry("scope", scope_app)],
    )


def fetch(server, method, path, **kwargs):
    async def run():
        async with httpx.AsyncClient(base_url=server.get_url("")) as client:
            return await client.request(method, path, **kwargs)

    return server.run_sync(run)


def test_routing_root_path_and_url_for(asgi_server):
    response = fetch(asgi_server, "GET", "/asgi/hello?q=1")

    assert response.status_code == 200
    assert response.json() == {
        "path": "/asgi/hello",
        "root_path": "/asgi",
        "url_for": asgi_server.get_url("/asgi/hello"),
        "query": "1",
    }


def test_path_params_are_percent_decoded(asgi_server):
    response = fetch(asgi_server, "GET", "/asgi/items/a%20b")

    assert response.json() == {"name": "a b"}


def test_scope(asgi_server):
    response = fetch(asgi_server, "GET", "/scope/a%20b")

    assert response.text == repr(
        {
            "path": "/scope/a b",
            "raw_path": b"/scope/a%20b",
            "root_path": "/scope",
            "spec_version": "2.4",
        },
    )


def test_not_found_comes_from_the_app(asgi_server):
    response = fetch(asgi_server, "GET", "/asgi/missing")

    assert response.status_code == 404
    assert response.text == "Not Found"


def test_without_slash_redirects(asgi_server):
    response = fetch(asgi_server, "GET", "/asgi")

    assert response.status_code == 301
    assert response.headers["Location"] == "/asgi/"


def test_response_has_no_tornado_default_headers(asgi_server):
    response = fetch(asgi_server, "GET", "/scope/")

    assert response.status_code == 200
    assert "Content-Type" not in response.headers
    assert "Server" not in response.headers
    assert "Date" not in response.headers
    assert "Etag" not in response.headers


def test_response_headers_are_sent_as_the_app_wrote_them(asgi_server):
    response = fetch(asgi_server, "GET", "/asgi/hello")

    assert response.headers["Content-Type"] == "application/json"
    assert "Etag" not in response.headers


def test_head(asgi_server):
    response = fetch(asgi_server, "HEAD", "/asgi/hello")

    assert response.status_code == 200
    assert response.content == b""


def test_no_content(asgi_server):
    response = fetch(asgi_server, "GET", "/asgi/no-content")

    assert response.status_code == 204
    assert response.content == b""


def test_request_body(asgi_server):
    response = fetch(asgi_server, "POST", "/asgi/upload", content=b"x" * 5_000_000)

    assert response.json()["size"] == 5_000_000


def test_chunked_request_body_arrives_in_parts(asgi_server):
    async def body():
        for _ in range(32):
            yield b"y" * 65536
            await asyncio.sleep(0)

    response = fetch(asgi_server, "POST", "/asgi/upload", content=body())

    assert response.json()["size"] == 32 * 65536
    assert response.json()["parts"] > 1


def test_app_can_respond_before_the_request_body_arrives(http_server):
    async def early(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"early"})

    server = http_server([asgi_entry("early", early)])

    async def body():
        for _ in range(8):
            yield b"z" * 65536
            await asyncio.sleep(0.01)

    async def run():
        async with httpx.AsyncClient(base_url=server.get_url("")) as client:
            first = await client.post("/early/", content=body())
            # The connection is still usable after the early response.
            second = await client.get("/early/")
            return first, second

    first, second = server.run_sync(run)

    assert (first.status_code, first.text) == (200, "early")
    assert (second.status_code, second.text) == (200, "early")


def test_streamed_response_arrives_in_parts(asgi_server):
    async def run():
        async with (
            httpx.AsyncClient(base_url=asgi_server.get_url("")) as client,
            client.stream("GET", "/asgi/stream") as response,
        ):
            return [part async for part in response.aiter_text()]

    parts = asgi_server.run_sync(run)

    assert len(parts) > 1
    assert "".join(parts) == "part 0\npart 1\npart 2\n"


def test_send_waits_for_a_client_that_does_not_read(http_server):
    sent = 0

    async def flood(scope, receive, send):
        nonlocal sent
        await send({"type": "http.response.start", "status": 200, "headers": []})
        for _ in range(64):
            await send(
                {"type": "http.response.body", "body": b"x" * 2**20, "more_body": True},
            )
            sent += 1
        await send({"type": "http.response.body", "body": b""})

    server = http_server([asgi_entry("flood", flood)])

    async def run():
        async with (
            httpx.AsyncClient(base_url=server.get_url("")) as client,
            client.stream("GET", "/flood/") as response,
        ):
            await asyncio.sleep(0.2)  # Do not read.
            sent_while_paused = sent
            received = sum([len(part) async for part in response.aiter_bytes()])
            return sent_while_paused, received

    sent_while_paused, received = server.run_sync(run)

    assert sent_while_paused < 32
    assert received == 64 * 2**20


def test_app_gets_disconnect_when_client_goes_away(http_server):
    received = []

    async def wait_for_disconnect(scope, receive, send):
        while (message := await receive())["type"] != "http.disconnect":
            received.append(message["type"])
        received.append(message["type"])

    server = http_server([asgi_entry("wait", wait_for_disconnect)])

    async def run():
        async with httpx.AsyncClient(base_url=server.get_url("")) as client:
            with pytest.raises(httpx.ReadTimeout):
                await client.get("/wait/", timeout=0.1)
        for _ in range(100):
            if "http.disconnect" in received:
                return
            await asyncio.sleep(0.01)

    server.run_sync(run)

    assert received == ["http.request", "http.disconnect"]


def test_client_disconnect_stops_streamed_response_without_error(
    http_server,
    caplog,
):
    sent = 0

    async def endless(_request):
        async def parts():
            nonlocal sent
            while True:
                yield b"x" * 1024
                sent += 1
                await asyncio.sleep(0.01)

        return StreamingResponse(parts())

    server = http_server(
        [asgi_entry("endless", Starlette(routes=[Route("/", endless)]))],
    )

    async def run():
        async with (
            httpx.AsyncClient(base_url=server.get_url("")) as client,
            client.stream("GET", "/endless/") as response,
        ):
            async for _ in response.aiter_bytes():
                break
        await asyncio.sleep(0.1)
        sent_after_close = sent
        await asyncio.sleep(0.1)
        return sent_after_close

    sent_after_close = server.run_sync(run)

    assert sent == sent_after_close
    assert not [r for r in caplog.records if r.levelno >= logging.ERROR]


def test_app_returning_without_a_response_is_an_error(http_server, caplog):
    async def no_response(scope, receive, send):
        pass

    server = http_server([asgi_entry("broken", no_response)])

    response = fetch(server, "GET", "/broken/")

    assert response.status_code == 500
    assert "ASGI app returned without completing the response" in caplog.text


def test_failing_factory_skips_only_that_app(http_server, caplog):
    def failing_factory(config, core):
        msg = "Boom"
        raise RuntimeError(msg)

    server = http_server(
        [
            ("http:asgi", {"name": "failing", "factory": failing_factory}),
            asgi_entry("asgi", starlette_app),
        ],
    )

    assert fetch(server, "GET", "/failing/").status_code == 404
    assert fetch(server, "GET", "/asgi/hello").status_code == 200
    assert "Loading failing failed." in caplog.text


def test_default_app_can_be_an_asgi_app(http_server):
    server = http_server([asgi_entry("asgi", starlette_app)], default_app="asgi")

    response = fetch(server, "GET", "/")

    assert response.status_code == 302
    assert response.headers["Location"] == "/asgi/"


def test_asgi_apps_are_on_the_client_list(asgi_server):
    response = fetch(asgi_server, "GET", "/mopidy/")

    assert 'href="/asgi/"' in response.text
    assert 'href="/scope/"' in response.text


def test_tornado_static_and_asgi_apps_on_the_same_port(http_server, tmp_path):
    class Hello(tornado.web.RequestHandler):
        def get(self):
            self.write("tornado")

    static_dir = tmp_path / "static"
    static_dir.mkdir()
    (static_dir / "index.html").write_text("static")

    server = http_server(
        [
            (
                "http:app",
                {"name": "tornado", "factory": lambda c, core: [("/", Hello)]},
            ),
            ("http:static", {"name": "static", "path": static_dir}),
            asgi_entry("asgi", starlette_app),
        ],
    )

    assert fetch(server, "GET", "/tornado/").text == "tornado"
    assert fetch(server, "GET", "/static/").text == "static"
    assert fetch(server, "GET", "/asgi/hello").json()["path"] == "/asgi/hello"
