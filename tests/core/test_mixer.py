from collections.abc import Iterator
from typing import cast
from unittest import mock

import pykka
import pytest
from pytest_mock import MockerFixture

from mopidy import core, mixer
from mopidy.config import Config
from mopidy.core._state_storage import MixerControllerState
from mopidy.testing import DummyMixer
from mopidy.types import Percentage


@pytest.fixture
def mixer_mock() -> mock.Mock:
    return mock.Mock(spec=mixer.Mixer)


@pytest.fixture
def core_with_mixer_mock(mixer_mock: mock.Mock) -> core.Core:
    return core.Core(
        config=Config({}),
        mixer=mixer_mock,
        backends=[],
    )


def test_get_volume(core_with_mixer_mock: core.Core, mixer_mock: mock.Mock) -> None:
    mixer_mock.get_volume.return_value.get.return_value = 30

    assert core_with_mixer_mock.mixer.get_volume() == 30
    mixer_mock.get_volume.assert_called_once_with()


def test_set_volume(core_with_mixer_mock: core.Core, mixer_mock: mock.Mock) -> None:
    mixer_mock.set_volume.return_value.get.return_value = True
    core_with_mixer_mock.mixer.set_volume(Percentage(30))

    mixer_mock.set_volume.assert_called_once_with(30)


def test_get_mute(core_with_mixer_mock: core.Core, mixer_mock: mock.Mock) -> None:
    mixer_mock.get_mute.return_value.get.return_value = True

    assert core_with_mixer_mock.mixer.get_mute() is True
    mixer_mock.get_mute.assert_called_once_with()


def test_set_mute(core_with_mixer_mock: core.Core, mixer_mock: mock.Mock) -> None:
    mixer_mock.set_mute.return_value.get.return_value = True
    core_with_mixer_mock.mixer.set_mute(True)

    mixer_mock.set_mute.assert_called_once_with(True)


@pytest.fixture
def core_without_mixer() -> core.Core:
    return core.Core(
        config=Config({}),
        mixer=None,
        backends=[],
    )


def test_none_mixer_get_volume_return_none_because_it_is_unknown(
    core_without_mixer: core.Core,
) -> None:
    assert core_without_mixer.mixer.get_volume() is None


def test_none_mixer_set_volume_return_false_because_it_failed(
    core_without_mixer: core.Core,
) -> None:
    assert core_without_mixer.mixer.set_volume(Percentage(30)) is False


def test_none_mixer_get_mute_return_none_because_it_is_unknown(
    core_without_mixer: core.Core,
) -> None:
    assert core_without_mixer.mixer.get_mute() is None


def test_none_mixer_set_mute_return_false_because_it_failed(
    core_without_mixer: core.Core,
) -> None:
    assert core_without_mixer.mixer.set_mute(True) is False


@pytest.fixture
def send(mocker: MockerFixture) -> mock.Mock:
    return mocker.patch.object(mixer.MixerListener, "send")


@pytest.fixture
def mixer_proxy() -> Iterator[mixer.MixerProxy]:
    yield cast(mixer.MixerProxy, DummyMixer.start(config={}).proxy())
    pykka.ActorRegistry.stop_all()


@pytest.fixture
def core_with_mixer_proxy(mixer_proxy: mixer.MixerProxy) -> core.Core:
    return core.Core(
        config=Config({}),
        mixer=mixer_proxy,
        backends=[],
    )


def test_listener_forwards_mixer_volume_changed_event_to_frontends(
    core_with_mixer_proxy: core.Core, send: mock.Mock
) -> None:
    assert core_with_mixer_proxy.mixer.set_volume(volume=Percentage(60)) is True
    assert send.call_args[0][0] == "volume_changed"
    assert send.call_args[1]["volume"] == 60


def test_listener_forwards_mixer_mute_changed_event_to_frontends(
    core_with_mixer_proxy: core.Core, send: mock.Mock
) -> None:
    core_with_mixer_proxy.mixer.set_mute(mute=True)

    assert send.call_args[0][0] == "mute_changed"
    assert send.call_args[1]["mute"] is True


def test_none_mixer_listener_forwards_mixer_volume_changed_event_to_frontends(
    core_without_mixer: core.Core, send: mock.Mock
) -> None:
    assert core_without_mixer.mixer.set_volume(volume=Percentage(60)) is False
    assert send.call_count == 0


def test_none_mixer_listener_forwards_mixer_mute_changed_event_to_frontends(
    core_without_mixer: core.Core, send: mock.Mock
) -> None:
    core_without_mixer.mixer.set_mute(mute=True)
    assert send.call_count == 0


@pytest.fixture
def bad_mixer() -> mock.Mock:
    bad_mixer = mock.Mock()
    bad_mixer.actor_ref.actor_class.__name__ = "DummyMixer"
    return bad_mixer


@pytest.fixture
def core_with_bad_mixer(bad_mixer: mock.Mock) -> core.Core:
    return core.Core(
        config=Config({}),
        mixer=bad_mixer,
        backends=[],
    )


def test_get_volume_bad_backend_raises_exception(
    bad_mixer: mock.Mock, core_with_bad_mixer: core.Core
) -> None:
    bad_mixer.get_volume.return_value.get.side_effect = Exception
    assert core_with_bad_mixer.mixer.get_volume() is None


def test_get_volume_bad_backend_returns_too_small_value(
    bad_mixer: mock.Mock, core_with_bad_mixer: core.Core
) -> None:
    bad_mixer.get_volume.return_value.get.return_value = -1
    assert core_with_bad_mixer.mixer.get_volume() is None


def test_get_volume_bad_backend_returns_too_large_value(
    bad_mixer: mock.Mock, core_with_bad_mixer: core.Core
) -> None:
    bad_mixer.get_volume.return_value.get.return_value = 1000
    assert core_with_bad_mixer.mixer.get_volume() is None


def test_get_volume_bad_backend_returns_wrong_type(
    bad_mixer: mock.Mock, core_with_bad_mixer: core.Core
) -> None:
    bad_mixer.get_volume.return_value.get.return_value = "12"
    assert core_with_bad_mixer.mixer.get_volume() is None


def test_set_volume_bad_backend_raises_exception(
    bad_mixer: mock.Mock, core_with_bad_mixer: core.Core
) -> None:
    bad_mixer.set_volume.return_value.get.side_effect = Exception
    assert not core_with_bad_mixer.mixer.set_volume(Percentage(30))


def test_set_volume_bad_backend_returns_wrong_type(
    bad_mixer: mock.Mock, core_with_bad_mixer: core.Core
) -> None:
    bad_mixer.set_volume.return_value.get.return_value = "done"
    assert not core_with_bad_mixer.mixer.set_volume(Percentage(30))


def test_get_mute_bad_backend_raises_exception(
    bad_mixer: mock.Mock, core_with_bad_mixer: core.Core
) -> None:
    bad_mixer.get_mute.return_value.get.side_effect = Exception
    assert core_with_bad_mixer.mixer.get_mute() is None


def test_get_mute_bad_backend_returns_wrong_type(
    bad_mixer: mock.Mock, core_with_bad_mixer: core.Core
) -> None:
    bad_mixer.get_mute.return_value.get.return_value = "12"
    assert core_with_bad_mixer.mixer.get_mute() is None


def test_set_mute_bad_backend_raises_exception(
    bad_mixer: mock.Mock, core_with_bad_mixer: core.Core
) -> None:
    bad_mixer.set_mute.return_value.get.side_effect = Exception
    assert not core_with_bad_mixer.mixer.set_mute(True)


def test_set_mute_bad_backend_returns_wrong_type(
    bad_mixer: mock.Mock, core_with_bad_mixer: core.Core
) -> None:
    bad_mixer.set_mute.return_value.get.return_value = "done"
    assert not core_with_bad_mixer.mixer.set_mute(True)


def test_state_save_mute(core_with_mixer_proxy: core.Core) -> None:
    volume = Percentage(32)
    mute = False
    target = MixerControllerState(volume=volume, mute=mute)
    core_with_mixer_proxy.mixer.set_volume(volume)
    core_with_mixer_proxy.mixer.set_mute(mute)
    value = core_with_mixer_proxy.mixer._save_state()
    assert target == value


def test_state_save_unmute(core_with_mixer_proxy: core.Core) -> None:
    volume = Percentage(33)
    mute = True
    target = MixerControllerState(volume=volume, mute=mute)
    core_with_mixer_proxy.mixer.set_volume(volume)
    core_with_mixer_proxy.mixer.set_mute(mute)
    value = core_with_mixer_proxy.mixer._save_state()
    assert target == value


def test_state_load(core_with_mixer_proxy: core.Core) -> None:
    core_with_mixer_proxy.mixer.set_volume(Percentage(11))
    volume = 45
    target = MixerControllerState(volume=volume)
    coverage = ["mixer"]
    core_with_mixer_proxy.mixer._load_state(state=target, coverage=coverage)
    assert volume == core_with_mixer_proxy.mixer.get_volume()


def test_state_load_not_covered(core_with_mixer_proxy: core.Core) -> None:
    core_with_mixer_proxy.mixer.set_volume(Percentage(21))
    core_with_mixer_proxy.mixer.set_mute(True)
    target = MixerControllerState(volume=56, mute=False)
    coverage = ["other"]
    core_with_mixer_proxy.mixer._load_state(state=target, coverage=coverage)
    assert core_with_mixer_proxy.mixer.get_volume() == 21
    assert core_with_mixer_proxy.mixer.get_mute() is True


def test_state_load_mute_on(core_with_mixer_proxy: core.Core) -> None:
    core_with_mixer_proxy.mixer.set_mute(False)
    assert core_with_mixer_proxy.mixer.get_mute() is False
    target = MixerControllerState(mute=True)
    coverage = ["mixer"]
    core_with_mixer_proxy.mixer._load_state(state=target, coverage=coverage)
    assert core_with_mixer_proxy.mixer.get_mute() is True


def test_state_load_mute_off(core_with_mixer_proxy: core.Core) -> None:
    core_with_mixer_proxy.mixer.set_mute(True)
    assert core_with_mixer_proxy.mixer.get_mute() is True
    target = MixerControllerState(mute=False)
    coverage = ["mixer"]
    core_with_mixer_proxy.mixer._load_state(state=target, coverage=coverage)
    assert core_with_mixer_proxy.mixer.get_mute() is False


def test_state_load_invalid_type(core_with_mixer_proxy: core.Core) -> None:
    with pytest.raises(TypeError):
        core_with_mixer_proxy.mixer._load_state(state=11, coverage=None)  # ty: ignore[invalid-argument-type]


def test_state_load_none(core_with_mixer_proxy: core.Core) -> None:
    core_with_mixer_proxy.mixer._load_state(state=None, coverage=None)  # ty: ignore[invalid-argument-type]
