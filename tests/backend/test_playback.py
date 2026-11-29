import pytest

from mopidy import backend
from mopidy.models import Track
from mopidy.types import DurationMs


def test_audio_argument_warns_at_caller():
    with pytest.warns(DeprecationWarning, match="PlaybackProvider") as records:
        backend.PlaybackProvider(object(), None)  # pyright: ignore[reportArgumentType]  # ty: ignore[invalid-argument-type]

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
def test_method_without_audio_actor_raises_runtime_error(method, args):
    provider = backend.PlaybackProvider(backend=None)  # pyright: ignore[reportArgumentType]  # ty: ignore[invalid-argument-type]

    with pytest.raises(RuntimeError, match="No audio actor"):
        getattr(provider, method)(*args)


def test_missing_backend_argument_raises_type_error():
    with pytest.raises(TypeError, match="backend"):
        backend.PlaybackProvider(object())  # pyright: ignore[reportCallIssue]  # ty: ignore[no-matching-overload]
