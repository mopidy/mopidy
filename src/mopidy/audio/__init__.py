import importlib
import warnings
from typing import TYPE_CHECKING, Any

__all__ = [
    "Audio",
    "AudioListener",
    "AudioProxy",
    "supported_uri_schemes",
]

# The private module that has each public name. Core and the bundled
# extensions import the names from these modules, so they cause no warnings.
_MODULES: dict[str, str] = {
    "Audio": "mopidy.audio._api",
    "AudioListener": "mopidy.audio._listener",
    "AudioProxy": "mopidy.audio._api",
    "supported_uri_schemes": "mopidy.audio._utils",
}

# The deprecated public names, mapped to a hint for the warning.
_DEPRECATED: dict[str, str] = {
    "Audio": (
        " Tests that drive core with a dummy audio layer use"
        " mopidy.testing.DummyServer."
    ),
    "AudioListener": (
        " Frontends get the playback events from mopidy.core.CoreListener."
    ),
    "AudioProxy": (
        " Backends get no audio argument, and create the PlaybackProvider with"
        " only the backend argument."
    ),
    "supported_uri_schemes": "",
}

# Type checkers see the public names as plain imports, and do not see
# `__getattr__()`, so that they still report unknown attributes.
if TYPE_CHECKING:
    from mopidy.audio._api import Audio, AudioProxy
    from mopidy.audio._listener import AudioListener
    from mopidy.audio._utils import supported_uri_schemes
else:

    def __getattr__(name: str) -> Any:
        if name not in _MODULES:
            msg = f"module {__name__!r} has no attribute {name!r}"
            raise AttributeError(msg)
        if name in _DEPRECATED:
            warnings.warn(
                f"mopidy.audio.{name} is deprecated since Mopidy 4.1, and will "
                f"be removed in Mopidy 5.0.{_DEPRECATED[name]}",
                DeprecationWarning,
                stacklevel=2,
            )
        return getattr(importlib.import_module(_MODULES[name]), name)
