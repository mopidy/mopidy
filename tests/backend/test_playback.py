from typing import Any

import pytest

from mopidy import backend
from mopidy.models import Track
from mopidy.types import DurationMs


def test_audio_argument_warns_at_caller() -> None:
    with pytest.warns(DeprecationWarning, match="PlaybackProvider") as records:
        backend.PlaybackProvider(object(), None)  # ty: ignore[invalid-argument-type]

    assert records[0].filename == __file__


@pytest.mark.parametrize(
    ("method", "args"),
    [
        ("pause", ()),
        ("play", ()),
        ("prepare_change", ()),
        ("resume", ()),
        ("seek", (DurationMs(0),)),
        ("stop", ()),
        ("change_track", (Track(uri="dummy:a"),)),
        ("get_time_position", ()),
    ],
)
def test_method_without_audio_actor_raises_runtime_error(
    method: str, args: tuple[Any, ...]
) -> None:
    provider = backend.PlaybackProvider(backend=None)  # ty: ignore[invalid-argument-type]

    with pytest.raises(RuntimeError, match="DummyServer"):
        getattr(provider, method)(*args)


def test_missing_backend_argument_raises_type_error() -> None:
    with pytest.raises(TypeError, match="backend"):
        backend.PlaybackProvider(object())  # ty: ignore[no-matching-overload]
