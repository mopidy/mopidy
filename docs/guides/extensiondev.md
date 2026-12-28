
# Extension development

Mopidy started as simply an MPD server that could play music from Spotify.
Early on, Mopidy got multiple "frontends" to expose Mopidy to more than just MPD
clients, including:

- the scrobbler frontend that scrobbles your listening history to your Last.fm
  account,
- the MPRIS frontend that integrates Mopidy into the Ubuntu Sound Menu, and
- the HTTP server and JavaScript player API making web based Mopidy clients
  possible.

In Mopidy 0.9 we added support for multiple music sources without stopping and
reconfiguring Mopidy, introducing:

- the local backend for playing music from your disk,
- the stream backend for playing Internet radio streams, and
- the Spotify and SoundCloud backends, for playing music directly from those
  services.

All of these are examples of what you can accomplish by creating a Mopidy
extension.

If you want to create your own Mopidy extension for something that does not
exist yet, this guide to extension development will help you get your extension
running in no time, and make it feel the way users would expect your extension
to behave.

## Extension or client?

Not everything that uses Mopidy must be an extension. If your program only needs
the [Core API](../reference/core.md), it can be a Mopidy client: a separate
program that uses the [WebSocket API](../reference/http.md#websocket-api). A
client can call all Core API methods, and gets the same events as a frontend.

Make a client if:

- your program needs access to hardware, such as GPIO. As a frontend, it can
  force you to run all of Mopidy with more privileges, often as root. As a
  client, only the client needs these privileges.
- your program runs on a different computer than Mopidy.
- you want to use a language other than Python.

Make an extension if:

- you want to add a music source or a mixer.
- you want to make a web client that users can install as a Mopidy extension.
  Mopidy's [web server](../reference/http-server.md) then hosts the web client.
- you want your program to start and stop together with Mopidy, and to use the
  Mopidy configuration file.

To make a client in JavaScript, use [Mopidy.js](../reference/js.md). For Python,
there is [mopidyapi](https://github.com/AsbjornOlling/mopidyapi), which is made
by the community and not maintained by the Mopidy project. For other languages,
use a WebSocket library and send [JSON-RPC 2.0
messages](../reference/http.md#json-rpc-20-messages).

The WebSocket API is part of the bundled [mopidy-http](../ext/http.md)
extension, which is enabled by default. To use a client on a different computer,
change the [`http/hostname`](../ext/http.md#httphostname) config value.

## Extension project template

We've made a [Copier](https://copier.readthedocs.io/) project template for
[creating new Mopidy extensions](https://github.com/mopidy/mopidy-ext-template).

By running a single command,
you're asked a few questions about the name of your extension, and then your
answers are used to create a folder structure similar to the above, with all the
needed files and most of the details filled in for you.

See the readme of [mopidy-ext-template](https://github.com/mopidy/mopidy-ext-template) for further details.

## Anatomy of an extension

Extensions are located in a Python package called `mopidy_something` where
"something" is the name of the application, library or web service you want to
integrate with Mopidy. So, for example, if you plan to add support for a service
named Soundspot to Mopidy, you would name your extension's Python package
`mopidy_soundspot`.

The extension must be registered on [PyPI](https://pypi.org/). The name of the
distribution on PyPI would be something like "mopidy-soundspot". This is the
name users will use when they install your extension from PyPI.

Mopidy extensions must be licensed under an Apache 2.0 (like Mopidy itself),
BSD, MIT or more liberal license to be able to be enlisted in the Mopidy
documentation. The license text should be included in the `LICENSE` file in
the root of the extension's Git repo.

Combining this together, we get the following folder structure for our
extension, mopidy-soundspot:

```text
mopidy-soundspot/           # The Git repo root
    pyproject.toml          # Project metadata and build configuration
    LICENSE                 # The license text
    README.md               # Document what it is and how to use it
    src/
        mopidy_soundspot/   # Your code
            __init__.py
            ext.conf        # Default config for the extension
            ...
    tests/
        __init__.py
        test_extension.py   # Tests for the extension
```

See the above project template for examples of each of the files.

## Extension registration

For Mopidy to find your extension, the extension must register an [entry point](https://packaging.python.org/en/latest/specifications/entry-points/) of the
`mopidy.ext` type.

This is done by adding a section like this to your
`pyproject.toml` file:

```toml title="mopidy-soundspot/pyproject.toml"
[project.entry-points."mopidy.ext"]
soundspot = "mopidy_soundspot:Extension"
```

In this example, the first part, `soundspot`, is your extensions "short name",
which is used to identify your extension in the Mopidy configuration file. The
second part, `mopidy_soundspot:Extension`, is the fully qualified name of your
Python module and extension class.

## Extension class

The root of your Python package should have a class named `Extension` which
inherits from Mopidy's extension base class, `mopidy.ext.Extension`. This
is the class referred to in the `project.entry-points` part of
`pyproject.toml`.

Any imports of other files in your extension, outside of Mopidy and its core
requirements, should be kept inside methods. This ensures that this file can be
imported without raising `ImportError` exceptions for missing dependencies,
etc.

The default configuration for the extension is defined by the
`get_default_config()` method in the `Extension` class which returns a
`ConfigParser` compatible config section. The config section's name must be
the same as the extension's short name, as defined in the
`project.entry-points` part of `pyproject.toml`, for example `soundspot`.

All extensions must include an `enabled` config which normally should default
to `true`.

Provide good defaults for all config values so that as few users as possible
will need to change them. The exception is if the config value has security
implications; in that case you should default to the most secure configuration.

Leave any configurations that don't have meaningful defaults blank, like
`username` and `password`. In the example below, we've chosen to maintain
the default config as a separate file named `ext.conf`. This makes it easy to
include the default config in documentation without duplicating it.

```python title="mopidy-soundspot/src/mopidy_soundspot/__init__.py"
import logging
import pathlib

import cyclopts

from mopidy import config, exceptions, ext

# If you need to log, use loggers named after the current Python module
logger = logging.getLogger(__name__)


class Extension(ext.Extension):
    dist_name = "mopidy-soundspot"
    ext_name = "soundspot"

    def get_default_config(self) -> str:
        return config.read(pathlib.Path(__file__).parent / "ext.conf")

    def get_config_schema(self) -> config.ConfigSchema:
        schema = super().get_config_schema()
        schema["username"] = config.String()
        schema["password"] = config.Secret()
        return schema

    def get_command(self) -> cyclopts.App:
        # To extend the `mopidy` command line interface:
        from .commands import app  # noqa: PLC0415

        return app

    def validate_environment(self) -> None:
        # Any manual checks of the environment to fail early.
        # Dependencies described by pyproject.toml are checked by Mopidy, so
        # you should not check their presence here.
        pass

    def setup(self, registry: ext.Registry) -> None:
        # You will typically only do one of the following things in a
        # single extension.

        # Register a frontend
        from .frontend import SoundspotFrontend  # noqa: PLC0415

        registry.add("frontend", SoundspotFrontend)

        # Register a backend
        from .backend import SoundspotBackend  # noqa: PLC0415

        registry.add("backend", SoundspotBackend)

        # Or nothing to register e.g. command extension
        pass
```

And this is the config file:

```ini title="mopidy-soundspot/src/mopidy_soundspot/ext.conf"
[soundspot]
enabled = true
username =
password =
```

For more detailed documentation on the extension class, see the ext-api.

## Example frontend

If you want to *use* Mopidy's core API from your extension, then you want to
implement a frontend.

The skeleton of a frontend would look like this. Notice that the frontend gets
passed a reference to the core API when it's created. See the
[Frontend API](../reference/frontend.md) for more details.

```python title="mopidy-soundspot/src/mopidy_soundspot/frontend.py"
import pykka

from mopidy import core


class SoundspotFrontend(pykka.ThreadingActor, core.CoreListener):
    def __init__(self, config, core):
        super().__init__()
        self.config = config
        self.core = core

    # Your frontend implementation
```

## Example backend

If you want to extend Mopidy to support new music and playlist sources, you
want to implement a backend. A backend does not have access to Mopidy's core
API at all, but it does have a bunch of interfaces it can implement to extend
Mopidy.

The skeleton of a backend would look like this. See the [Backend API](../reference/backend.md) for more
details.

```python title="mopidy-soundspot/src/mopidy_soundspot/backend.py"
import pykka

from mopidy import backend


class SoundspotBackend(pykka.ThreadingActor, backend.Backend):
    def __init__(self, *, config):
        super().__init__(config=config)
        self.config = config

    # Your backend implementation
```

## Example command

If you want to extend the Mopidy with a new helper not run from the server,
such as scanning for media, adding a command is the way to go. Your top level
command name will always match your extension name, but you are free to add
sub-commands with names of your choosing.

The skeleton of a `mopidy soundspot reticulate` command would look like this.
See the [Cyclopts documentation](https://cyclopts.readthedocs.io/) for more
details.

```python title="mopidy-soundspot/src/mopidy_soundspot/commands.py"
import cyclopts

app = cyclopts.App(help="Some text that will show up in --help")


@app.command(help="Reticulate the Soundspot library.")
def reticulate(*, degrees: int) -> None:
    # Your command implementation
    print("Reticulating {degrees} degrees...")
```

To register your commands, make sure to return the `app` instance from your
`mopidy.ext.Extension.get_command()` implementation.

## Example web application

Extensions can use Mopidy's built-in web server to host static web clients as
well as WSGI web applications. For several examples, see the
[HTTP server API](../reference/http-server.md) docs or explore with the
[mopidy-api-explorer](https://mopidy.com/ext/api-explorer) extension.

## Python conventions

In general, it would be nice if Mopidy extensions followed the same
codestyle as Mopidy itself, as they're part of the same ecosystem.

## Use of Mopidy APIs

When writing an extension, you should only use APIs documented in the
[Reference](../reference/index.md) section. Any package or module whose name
starts with an underscore (e.g. `mopidy._internal`) is considered private, may
change at any time, and should not be used by extensions.

Mopidy performs type checking to help catch extension bugs. This applies to
both frontend calls into core and return values from backends. Additionally,
model fields always get validated to further guard against bad data.

## Logging in extensions

For servers like Mopidy, logging is essential for understanding what's
going on. We use the `logging` module from Python's standard library. When
creating a logger, always namespace the logger using your Python package name
as this will be visible in Mopidy's debug log:

```python
import logging

logger = logging.getLogger(__name__)
```

When logging at logging level `info` or higher (i.e. `warning`, `error`,
and `critical`, but not `debug`) the log message will be displayed to all
Mopidy users. Thus, the log messages at those levels should be well written and
easy to understand.

As the logger name is not included in Mopidy's default logging format, you
should make it obvious from the log message who is the source of the log
message. For example:

```text
Loaded 17 Soundspot playlists
```

Is much better than:

```text
Loaded 17 playlists
```

If you want to turn on debug logging for your own extension, but not for
everything else due to the amount of noise, see the docs for the
`loglevels/*` config section.

## Making HTTP requests from extensions

Many Mopidy extensions need to make HTTP requests to use some web API. Here's a
few recommendations to those extensions.

### Proxies

If you make HTTP requests please make sure to respect the [proxy
config](../usage/config.md#proxy-section), so that all the requests you make go
through the proxy configured by the Mopidy user. To make this easier for
extension developers, the helper function [mopidy.httpclient.format_proxy][] was
added in Mopidy 1.1. This function returns the proxy settings [formatted the way
Requests expects](https://requests.readthedocs.io/en/latest/user/advanced/#proxies).

### User-Agent strings

When you make HTTP requests, it's helpful for debugging and usage analysis if
the client identifies itself with a proper User-Agent string. In Mopidy 1.1, we
added the helper function [mopidy.httpclient.format_user_agent][]. Here's
an example of how to use it:

```python
>>> from importlib.metadata import version
>>> from mopidy import httpclient
>>> import mopidy_soundspot
>>> dist_name = mopidy_soundspot.Extension.dist_name
>>> httpclient.format_user_agent(f'{dist_name}/{version(dist_name)}')
'mopidy-soundspot/2.0.0 Mopidy/4.1.0 Python/3.13.2'
```

### Example using HTTPX

Most Mopidy extensions that make HTTP requests use either the
[HTTPX](https://www.python-httpx.org/) or
[Requests](https://requests.readthedocs.io/) library to do so.

If you're using HTTPX, you can create a session object like this:

```python
from importlib.metadata import version

import httpx
from mopidy import httpclient

import mopidy_soundspot

dist_name = mopidy_soundspot.Extension.dist_name

client = httpx.Client(
    proxy=httpclient.format_proxy(proxy_config),
    headers={
        "user-agent": httpclient.format_user_agent(f"{dist_name}/{version(dist_name)}"),
    },
)
response = client.get("https://example.com")
```

For further details, see HTTPX' docs on [clients](https://www.python-httpx.org/advanced/clients/).

### Example using Requests

When using Requests, the most convenient way to make sure the proxy and
User-Agent header is set properly is to create a Requests session object and use
that object to make all your HTTP requests:

```python
from importlib.metadata import version

import requests
from mopidy import httpclient

import mopidy_soundspot


def get_requests_session(proxy_config, user_agent):
    proxy = httpclient.format_proxy(proxy_config)
    full_user_agent = httpclient.format_user_agent(user_agent)

    session = requests.Session()
    session.proxies.update({"http": proxy, "https": proxy})
    session.headers.update({"user-agent": full_user_agent})

    return session


dist_name = mopidy_soundspot.Extension.dist_name

# mopidy_config is the config object passed to your frontend/backend
# constructor
session = get_requests_session(
    proxy_config=mopidy_config["proxy"],
    user_agent=f"{dist_name}/{version(dist_name)}",
)
response = session.get("https://example.com")
```

For further details, see Requests' docs on [session objects](https://requests.readthedocs.io/en/latest/user/advanced/#proxies).

## Testing extensions

Creating test cases for your extensions makes them much simpler to maintain
over the long term. It can also make it easier for you to review and accept
pull requests from other contributors knowing that they will not break the
extension in some unanticipated way.

Before getting started, it is important to familiarize yourself with the
Python [mock library](https://docs.python.org/dev/library/unittest.mock.html).

When it comes to running tests, Mopidy typically makes use of testing tools
like [tox](https://tox.readthedocs.io/) and
[pytest](https://docs.pytest.org/).

### Testing approach

To a large extent the testing approach to follow depends on how your extension
is structured, which parts of Mopidy it interacts with, and if it uses any third
party APIs or makes any HTTP requests to the outside world.

The sections that follow contain code extracts that highlight some of the
key areas that should be tested. For more exhaustive examples, you may want to
take a look at the test cases that ship with Mopidy itself which covers
everything from instantiating various controllers, reading configuration files,
and simulating events that your extension can listen to.

In general your tests should cover the extension definition, the relevant
Mopidy controllers, and the backend and/or frontend Pykka actors that form part
of the extension.

### Testing the extension definition

Test cases for checking the definition of the extension should ensure that:

- the extension provides a `ext.conf` configuration file containing the
  relevant parameters with their default values,
- that the config schema is fully defined, and
- that the extension's actor(s) are added to the Mopidy registry on setup.

An example of what these tests could look like is provided below:

```python title="mopidy-soundspot/tests/test_extension.py"
def test_get_default_config():
    ext = Extension()
    config = ext.get_default_config()

    assert "[my_extension]" in config
    assert "enabled = true" in config
    assert "param_1 = value_1" in config
    assert "param_2 = value_2" in config
    assert "param_n = value_n" in config


def test_get_config_schema():
    ext = Extension()
    schema = ext.get_config_schema()

    assert "enabled" in schema
    assert "param_1" in schema
    assert "param_2" in schema
    assert "param_n" in schema


def test_setup():
    registry = mock.Mock()

    ext = Extension()
    ext.setup(registry)
    calls = [
        mock.call("frontend", frontend_lib.MyFrontend),
        mock.call("backend", backend_lib.MyBackend),
    ]
    registry.add.assert_has_calls(calls, any_order=True)
```

### Testing backend actors

Backends can usually be constructed with a small mockup of the configuration
file:

```python
@pytest.fixture
def config():
    return {
        "http": {"hostname": "127.0.0.1", "port": "6680"},
        "proxy": {"hostname": "host_mock", "port": "port_mock"},
        "my_extension": {
            "enabled": True,
            "param_1": "value_1",
            "param_2": "value_2",
            "param_n": "value_n",
        },
    }


def get_backend(config):
    return backend.MyBackend(config=config)
```

The following libraries might be useful for mocking any HTTP requests that
your extension makes:

- [pytest-httpx](https://pypi.org/project/pytest-httpx/) - A pytest plugin for
  mocking HTTPX requests.
- [responses](https://pypi.org/project/responses) - A utility library for
  mocking out the Requests Python library.
- [vcrpy](https://pypi.org/project/vcrpy) - Automatically mock your HTTP
  interactions to simplify and speed up testing.

At the very least, you'll probably want to mock out the API's that you use to
avoid any unintended requests from being made by your backend during
testing.

Backend tests should also ensure that:

- the backend provides a unique URI scheme,
- that it sets up the various providers (e.g. library, playback, etc.)

```python title="mopidy-soundspot/tests/test_extension.py"
def test_uri_schemes(config):
    backend = get_backend(config)

    assert "my_scheme" in backend.uri_schemes


def test_init_sets_up_the_providers(config):
    backend = get_backend(config)

    assert isinstance(backend.library, library.MyLibraryProvider)
    assert isinstance(backend.playback, playback.MyPlaybackProvider)
```

Once you have a backend instance to work with, testing the various playback,
library, and other providers is straight forward and should not require any
special setup or processing.

### Testing libraries

Library test cases should cover the implementations of the standard Mopidy
API (e.g. `browse`, `lookup`, `refresh`, `get_images`, `search`,
etc.)

### Testing playback controllers

Testing `change_track` and `translate_uri` is probably the highest
priority, since these methods are used to prepare the track and provide its
audio URL to Mopidy's core for playback.

### Testing frontends

Most frontends use core, so a frontend test needs a running core.
[`DummyServer`][mopidy.testing.DummyServer] starts core with a dummy backend,
dummy playback and a dummy mixer, and stops them when the test ends. Use it in
a pytest fixture:

```python title="mopidy-soundspot/tests/conftest.py"
import pytest
from mopidy.testing import DummyServer

from mopidy_soundspot.frontend import SoundspotFrontend


@pytest.fixture
def server():
    with DummyServer(config={"soundspot": {"enabled": True}}) as server:
        yield server


@pytest.fixture
def frontend(server: DummyServer):
    actor_ref = SoundspotFrontend.start(server.config, server.core)
    yield actor_ref.proxy()
    actor_ref.stop()
```

The `frontend` fixture uses the `server` fixture, so the frontend stops before
core stops.

In the test, add tracks to the dummy backend, and send calls to core as a
client does.
To make an event that comes from playback, use the playback triggers in
[`server.playback`][mopidy.testing.DummyServer.playback]. This test plays a
track, and then makes the stream reach its end:

```python title="mopidy-soundspot/tests/test_frontend.py"
from mopidy.models import Track


def test_shows_the_next_track_when_the_stream_ends(server, frontend):
    server.backend.add_tracks(
        Track(uri="dummy:track:1", name="First", length=40000),
        Track(uri="dummy:track:2", name="Second", length=40000),
    ).get()
    server.core.tracklist.add(uris=["dummy:track:1", "dummy:track:2"]).get()
    server.core.playback.play().get()

    server.playback.end_stream()
    server.wait_for_core()

    assert frontend.get_now_playing().get() == "Second"
```

When [`wait_for_core()`][mopidy.testing.DummyServer.wait_for_core] returns,
the core events are in the inbox of the frontend. The call to the frontend
method `get_now_playing()` goes into the same inbox, so the frontend handles the
events before it answers.

Calls to core and to the frontend give `pykka.Future` objects. Add `.get()` to
get the value. See the [Pykka docs](https://pykka.readthedocs.io/) for more
about actors and proxies.

The [Testing API](../reference/testing.md) has the other playback triggers and
the data that you can add to the dummy backend.

### Triggering events

A frontend gets events from core, and possibly from other actors. Use the
method that agrees with the event:

- For an event that comes from playback, for example the end of a stream, use
  the playback triggers in [`server.playback`][mopidy.testing.DummyServer.playback].
- For a core event, call the core method that causes it. For example,
  `server.core.tracklist.set_repeat(True).get()` causes the `options_changed`
  event.
- For an event that your extension sends, send it as your extension does. Then
  make a call to the actor that gets the event, before you read the result.
  [`wait_for_core()`][mopidy.testing.DummyServer.wait_for_core] does not wait
  for events that do not go through core.

Do not patch `mopidy.listener.send`. The patch stops the core events, so the
frontend does not get them.

To test one event handler with no actors, make an instance of the frontend,
and call `on_event()` directly:

```python
from unittest import mock

from mopidy.types import PlaybackState


def test_playback_state_changed():
    frontend = SoundspotFrontend(config={}, core=mock.Mock())

    frontend.on_event(
        "playback_state_changed",
        old_state=PlaybackState.STOPPED,
        new_state=PlaybackState.PLAYING,
    )

    assert frontend.state == PlaybackState.PLAYING
```

### Making the backend fail

To test how your frontend handles a backend operation that fails, make a
subclass of [`DummyBackend`][mopidy.testing.DummyBackend], and replace one
provider method with a mock. In this test module, the `server` fixture uses
a backend where each save of a playlist fails. The `frontend` fixture from
`conftest.py` uses this `server` fixture:

```python title="mopidy-soundspot/tests/test_frontend_errors.py"
from unittest import mock

import pytest
from mopidy.testing import DummyBackend, DummyServer


class SaveFailsBackend(DummyBackend):
    def __init__(self, config):
        super().__init__(config)
        self.playlists.save = mock.Mock(return_value=None)


@pytest.fixture
def server():
    with DummyServer(
        backend=SaveFailsBackend,
        config={"soundspot": {"enabled": True}},
    ) as server:
        yield server


def test_shows_an_error_when_the_playlist_save_fails(frontend):
    frontend.save_queue_as_playlist("Party").get()

    assert frontend.get_error().get() == "Could not save the playlist"
```

Keep mocks to a minimum. A mock depends on how `DummyBackend` is built, so it
can break when `DummyBackend` changes. To make a track fail when it plays, use
the playback trigger
[`fail_track()`][mopidy.testing.DummyPlayback.fail_track] instead.

For further details and examples, refer to the
[/tests](https://github.com/mopidy/mopidy/tree/main/tests)
directory in the Mopidy repo.

## Sharing your extension

Start your `README.md` with a sentence that tells users what they can do
with your extension. For example, “mopidy-soundspot lets you search Soundspot
and play tracks from your account in Mopidy.”

Help users try it out:

- Mention any prerequisites, such as a paid account or a separate service.
- Show how to install the extension, configure it, and check that it works.
  For mopidy-soundspot, you could show how to find and play a track.
- If you're building a web client, include a screenshot of the player or a
  link to a live demo so users can see it before installing it.

When you publish your first release, introduce it on the
[Discourse forum](https://discourse.mopidy.com/). Link to your README and
let users know where to report problems or suggest improvements.

Add your extension to the [extension registry](https://mopidy.com/ext/) with a
pull request to [mopidy/website](https://github.com/mopidy/website), so that
users can find it.
