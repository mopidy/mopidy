from unittest import mock

import pytest

from mopidy._lib.gi import Gst
from mopidy.audio._gst.mixer import GstSoftwareMixerAdapter
from mopidy.types import Percentage


@pytest.fixture
def element():
    return Gst.ElementFactory.make("volume")


@pytest.fixture
def mixer():
    return mock.Mock()


@pytest.fixture
def adapter(element, mixer):
    adapter = GstSoftwareMixerAdapter(mixer)
    adapter.setup(element, mock.Mock())
    return adapter


@pytest.mark.parametrize(
    ("volume", "gst_volume"),
    [(0, 0.0), (10, 0.001), (50, 0.125), (100, 1.0)],
)
def test_volume_scale_is_cubic(adapter, element, volume, gst_volume) -> None:
    adapter.set_volume(Percentage(volume))

    assert element.get_property("volume") == pytest.approx(gst_volume)


@pytest.mark.parametrize("volume", range(0, 101, 10))
def test_get_volume_returns_the_volume_that_was_set(adapter, mixer, volume) -> None:
    adapter.set_volume(Percentage(volume))

    assert adapter.get_volume() == volume
    mixer.trigger_volume_changed.assert_called_once_with(volume)
