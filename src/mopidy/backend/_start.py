from __future__ import annotations

import inspect
import warnings
from typing import TYPE_CHECKING, Any, cast

from ._backend import Backend
from ._playback import _audio_context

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

    The backend gets `audio` only if its `__init__()` has an `audio` parameter.

    Args:
        backend_class: The backend class to start.
        config: The Mopidy config.
        audio: The audio actor.
    """
    kwargs: dict[str, Any] = {"config": config}
    if _takes_audio(backend_class):
        warnings.warn(
            f"The backend {backend_class.__module__}.{backend_class.__qualname__} "
            "takes an audio argument in __init__(). This is deprecated since "
            "Mopidy 4.1, and will be removed in Mopidy 5.0. Remove the audio "
            "argument, and create the PlaybackProvider with only the backend "
            "argument.",
            DeprecationWarning,
            stacklevel=2,
        )
        kwargs["audio"] = audio
    token = _audio_context.set(audio)
    try:
        return cast("BackendProxy", backend_class.start(**kwargs).proxy())
    finally:
        _audio_context.reset(token)


def _takes_audio(backend_class: type[BackendActor]) -> bool:
    init = backend_class.__init__
    if init is Backend.__init__:
        return False
    return "audio" in inspect.signature(init).parameters
