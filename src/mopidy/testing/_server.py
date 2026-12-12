from __future__ import annotations

import contextlib
import tempfile
from typing import TYPE_CHECKING, Any, Self, cast, overload

from pykka.messages import ProxyCall

from mopidy.backend._start import start_backend_actor
from mopidy.config import Config
from mopidy.core import Core

from ._audio import DummyAudio
from ._backend import DummyBackend, DummyBackendProxy
from ._mixer import DummyMixer
from ._playback import DummyPlayback

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from types import TracebackType

    from mopidy.audio._api import AudioProxy
    from mopidy.backend import Backend, BackendActor, BackendProxy
    from mopidy.core import CoreProxy
    from mopidy.mixer import MixerProxy


class DummyServer[P: BackendProxy = DummyBackendProxy]:
    """A context manager that runs core with dummy playback and a dummy mixer.

    Enter starts the dummy playback, the dummy mixer, the backends and core.
    Exit stops them, also when the body of the `with` statement raises an
    exception.

    Args:
        config: A partial config. Each section is merged over the defaults.
            The `core` section has these defaults: `max_tracklist_length` is
            10000, `restore_state` is `False`, and `data_dir` is a temporary
            directory that exit deletes.
        backend: The class of the first backend. The default is
            [DummyBackend][mopidy.testing.DummyBackend].
        extra_backends: The classes of more backends.
        mixer: If `False`, core starts with no mixer, as with the config
            `audio/mixer = none`.

    The type parameter is the type of the proxy of the first backend. With the
    default backend, it is
    [DummyBackendProxy][mopidy.testing.DummyBackendProxy]. With another
    backend, it is [BackendProxy][mopidy.backend.BackendProxy], unless you
    give the proxy type of your backend:

    ```python
    class MyBackendProxy(BackendProxy):
        my_method = proxy_method(MyBackend.my_method)

    with DummyServer[MyBackendProxy](backend=MyBackend) as server:
        server.backend.my_method().get()
    ```
    """

    core: CoreProxy
    """The core actor."""

    backend: P
    """The first backend actor."""

    backends: list[BackendProxy]
    """All backend actors, the first backend first."""

    playback: DummyPlayback
    """The playback triggers: methods that make playback events happen."""

    config: Config
    """The merged config. Each backend gets this config."""

    @overload
    def __init__(
        self: DummyServer[DummyBackendProxy],
        *,
        config: Mapping[str, Mapping[str, Any]] | None = None,
        extra_backends: Sequence[type[Backend]] = (),
        mixer: bool = True,
    ) -> None: ...

    @overload
    def __init__(
        self: DummyServer[BackendProxy],
        *,
        config: Mapping[str, Mapping[str, Any]] | None = None,
        backend: type[Backend],
        extra_backends: Sequence[type[Backend]] = (),
        mixer: bool = True,
    ) -> None: ...

    @overload
    def __init__(
        self,
        *,
        config: Mapping[str, Mapping[str, Any]] | None = None,
        backend: type[Backend],
        extra_backends: Sequence[type[Backend]] = (),
        mixer: bool = True,
    ) -> None: ...

    def __init__(
        self,
        *,
        config: Mapping[str, Mapping[str, Any]] | None = None,
        backend: type[Backend] = DummyBackend,
        extra_backends: Sequence[type[Backend]] = (),
        mixer: bool = True,
    ) -> None:
        self._partial_config = config or {}
        self._backend_classes = [backend, *extra_backends]
        self._has_mixer = mixer
        self._mixer: MixerProxy | None = None
        self._exit_stack = contextlib.ExitStack()

    def __enter__(self) -> Self:
        with contextlib.ExitStack() as stack:
            data_dir = stack.enter_context(
                tempfile.TemporaryDirectory(prefix="mopidy-testing-")
            )
            self.config = self._merge_config(data_dir)

            mixer = None
            if self._has_mixer:
                mixer = cast("MixerProxy", DummyMixer.start(config=self.config).proxy())
                stack.callback(mixer.actor_ref.stop)

            audio = DummyAudio.start().proxy()
            stack.callback(audio.actor_ref.stop)
            audio_proxy = cast("AudioProxy", audio)

            backends: list[BackendProxy] = []
            for backend_class in self._backend_classes:
                proxy = start_backend_actor(
                    cast("type[BackendActor]", backend_class),
                    config=self.config,
                    audio=audio_proxy,
                )
                stack.callback(proxy.actor_ref.stop)
                backends.append(proxy)
            for proxy in backends:
                proxy.ping().get()
            backends_with_playback = {
                scheme: proxy
                for proxy in backends
                if proxy.has_playback().get()
                for scheme in proxy.uri_schemes.get()
            }

            core = cast(
                "CoreProxy",
                Core.start(
                    config=self.config,
                    mixer=mixer,
                    backends=backends,
                    audio=audio_proxy,
                ).proxy(),
            )
            stack.callback(core.actor_ref.stop)
            core.actor_ref.ask(ProxyCall(attr_path=("_setup",), args=(), kwargs={}))
            stack.callback(
                core.actor_ref.ask,
                ProxyCall(attr_path=("_teardown",), args=(), kwargs={}),
            )

            self.core = core
            self.backend = cast("P", backends[0])
            self.backends = backends
            self._mixer = mixer
            self.playback = DummyPlayback(
                audio,
                backends=backends_with_playback,
                wait_for_core=self.wait_for_core,
            )
            self._exit_stack = stack.pop_all()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self._exit_stack.close()

    @property
    def mixer(self) -> MixerProxy:
        """The mixer actor, a [DummyMixer][mopidy.testing.DummyMixer].

        Raises:
            RuntimeError: If the server has no mixer.
        """
        if self._mixer is None:
            msg = "DummyServer has no mixer, because it was started with mixer=False"
            raise RuntimeError(msg)
        return self._mixer

    def wait_for_core(self) -> None:
        """Wait for core to handle the messages in its inbox.

        When this method returns, core has handled each message that was in
        its inbox at the call, and each
        [CoreListener][mopidy.core.CoreListener] event that core sent then is
        in the inbox of each listener. This method does not wait for the
        listeners to handle the events.

        Call this method if an action sends a message to core and does not
        wait for the answer, before you read the result from something that
        is not core, for example a listener or the mixer. A call to core
        needs no wait, because core handles its messages in order.
        """
        # The inbox of an actor is a FIFO queue, so a round trip to core
        # returns after core has handled each earlier message.
        self.core.get_version().get()

    def _merge_config(self, data_dir: str) -> Config:
        sections: dict[str, dict[str, Any]] = {
            "core": {
                "max_tracklist_length": 10000,
                "restore_state": False,
                "data_dir": data_dir,
            },
        }
        for name, values in self._partial_config.items():
            sections[name] = {**sections.get(name, {}), **values}
        return Config(sections)
