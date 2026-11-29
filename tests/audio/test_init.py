import subprocess
import sys
import textwrap
import warnings

import pytest

import mopidy.audio
from mopidy.audio import _api
from mopidy.audio._listener import AudioListener
from mopidy.audio._utils import supported_uri_schemes


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("AudioListener", AudioListener),
        ("supported_uri_schemes", supported_uri_schemes),
    ],
)
def test_import_of_deprecated_name_warns_at_importing_module(name, expected):
    with warnings.catch_warnings(record=True) as records:
        warnings.simplefilter("always")
        namespace = {}
        exec(f"from mopidy.audio import {name}", namespace)  # noqa: S102

    assert namespace[name] is expected
    assert records
    for record in records:
        assert record.category is DeprecationWarning
        assert f"mopidy.audio.{name} is deprecated" in str(record.message)
        assert record.filename == "<string>"


@pytest.mark.parametrize("name", ["AudioListener", "supported_uri_schemes"])
def test_attribute_access_of_deprecated_name_warns_at_caller(name):
    with warnings.catch_warnings(record=True) as records:
        warnings.simplefilter("always")
        getattr(mopidy.audio, name)

    assert len(records) == 1
    assert records[0].category is DeprecationWarning
    assert records[0].filename == __file__


def test_audio_and_audio_proxy_import_with_no_warning():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        from mopidy.audio import Audio, AudioProxy  # noqa: PLC0415

    assert Audio is _api.Audio
    assert AudioProxy is _api.AudioProxy


def test_unknown_attribute_raises_attribute_error():
    with pytest.raises(AttributeError, match="no attribute 'foo'"):
        _ = mopidy.audio.foo  # pyright: ignore[reportAttributeAccessIssue]  # ty: ignore[unresolved-attribute]


def test_mopidy_modules_import_with_no_audio_deprecation_warning():
    code = textwrap.dedent(
        """
        import importlib
        import warnings
        from pathlib import Path

        warnings.filterwarnings(
            "error", message=r"mopidy\\.audio\\.", category=DeprecationWarning
        )

        import mopidy

        # `pkgutil.walk_packages()` skips namespace packages, such as
        # `mopidy._exts`, so find the modules from the files.
        root = Path(mopidy.__file__).parent.parent
        for path in sorted(root.joinpath("mopidy").rglob("*.py")):
            parts = path.relative_to(root).with_suffix("").parts
            if parts[-1] == "__init__":
                parts = parts[:-1]
            if parts[-1] != "__main__":
                importlib.import_module(".".join(parts))
        """
    )

    result = subprocess.run(  # noqa: S603
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
