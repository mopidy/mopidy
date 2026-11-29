from mopidy.models import Track
from tests.testing import TRACK_A


def test_add_tracks_replaces_a_track_with_the_same_uri(server):
    new_track = Track(uri=TRACK_A.uri, name="new")

    server.backend.add_tracks(TRACK_A).get()
    server.backend.add_tracks(new_track).get()

    assert server.core.library.lookup(uris=[TRACK_A.uri]).get() == {
        TRACK_A.uri: [new_track]
    }
