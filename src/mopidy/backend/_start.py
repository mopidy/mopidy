from __future__ import annotations

from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from mopidy.audio._api import AudioProxy
    from mopidy.config import Config

    from ._backend import BackendActor, BackendProxy


def start_backend_actor(
    backend_class: type[BackendActor],
    *,
    config: Config,
    audio: AudioProxy,
) -> BackendProxy:
    """Start a backend actor.

    Args:
        backend_class: The backend class to start.
        config: The Mopidy config.
        audio: The audio actor.
    """
    return cast("BackendProxy", backend_class.start(config=config, audio=audio).proxy())
