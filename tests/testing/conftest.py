from collections.abc import Iterator

import pykka
import pytest

from mopidy.testing import DummyServer
from tests.testing import CoreEventRecorder


@pytest.fixture
def server() -> Iterator[DummyServer]:
    with DummyServer() as server:
        yield server


@pytest.fixture
def recorder() -> Iterator[pykka.ActorProxy[CoreEventRecorder]]:
    ref = CoreEventRecorder.start()
    yield ref.proxy()
    ref.stop()
