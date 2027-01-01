import pathlib
import platform
import shutil
import tempfile
from collections.abc import Iterable
from typing import Any, ClassVar, cast

import pykka
import pytest

from mopidy import core
from mopidy._exts.m3u.backend import M3UBackend
from mopidy.backend import BackendProxy
from mopidy.config import Config
from mopidy.models import Playlist, Ref, Track
from mopidy.types import Uri
from tests import path_to_data_dir


def generate_song(i: int) -> str:
    return f"dummy:track:song{i}"


class TestM3UPlaylistsProvider:
    backend_class = M3UBackend
    config_data: ClassVar[dict[str, dict[str, Any]]] = {
        "m3u": {
            "enabled": True,
            "base_dir": None,
            "default_encoding": "latin-1",
            "default_extension": ".m3u",
            "playlists_dir": path_to_data_dir(""),
        },
    }

    def setup_method(self) -> None:
        self.config_data["m3u"]["playlists_dir"] = pathlib.Path(tempfile.mkdtemp())
        self.playlists_dir = self.config_data["m3u"]["playlists_dir"]
        self.base_dir = self.config_data["m3u"]["base_dir"] or self.playlists_dir

        config = Config(self.config_data)
        backend = cast(BackendProxy, M3UBackend.start(config=config).proxy())
        self.core = core.Core(config=config, backends=[backend])

    def teardown_method(self) -> None:
        pykka.ActorRegistry.stop_all()

        if self.playlists_dir.exists():
            shutil.rmtree(str(self.playlists_dir))

    def create_playlist(self, name: str) -> Playlist:
        playlist = self.core.playlists.create(name)
        assert playlist is not None
        return playlist

    def save_playlist(self, playlist: Playlist) -> Playlist:
        saved_playlist = self.core.playlists.save(playlist)
        assert saved_playlist is not None
        return saved_playlist

    def lookup_playlist(self, uri: Uri) -> Playlist:
        playlist = self.core.playlists.lookup(uri)
        assert playlist is not None
        return playlist

    def test_created_playlist_is_persisted(self) -> None:
        uri = "m3u:test.m3u"
        path = self.playlists_dir / "test.m3u"
        assert not path.exists()

        playlist = self.create_playlist("test")
        assert playlist.name == "test"
        assert uri == playlist.uri
        assert path.exists()

    def test_create_sanitizes_playlist_name(self) -> None:
        playlist = self.create_playlist("  ../../test FOO baR ")
        assert playlist.name == "..|..|test FOO baR"
        path = self.playlists_dir / "..|..|test FOO baR.m3u"
        assert self.playlists_dir == path.parent
        assert path.exists()

    def test_saved_playlist_is_persisted(self) -> None:
        uri1 = "m3u:test1.m3u"
        uri2 = "m3u:test2.m3u"

        path1 = self.playlists_dir / "test1.m3u"
        path2 = self.playlists_dir / "test2.m3u"

        playlist = self.create_playlist("test1")
        assert playlist.name == "test1"
        assert uri1 == playlist.uri
        assert path1.exists()
        assert not path2.exists()

        playlist = self.save_playlist(playlist.replace(name="test2"))
        assert playlist.name == "test2"
        assert uri2 == playlist.uri
        assert not path1.exists()
        assert path2.exists()

    def test_deleted_playlist_is_removed(self) -> None:
        uri = "m3u:test.m3u"
        path = self.playlists_dir / "test.m3u"

        assert not path.exists()

        playlist = self.create_playlist("test")
        assert playlist.name == "test"
        assert uri == playlist.uri
        assert path.exists()

        success = self.core.playlists.delete(playlist.uri)
        assert success
        assert not path.exists()

    def test_delete_on_path_outside_playlist_dir_returns_none(self) -> None:
        success = self.core.playlists.delete(Uri("m3u:///etc/passwd"))

        assert not success

    def test_playlist_contents_is_written_to_disk(self) -> None:
        track = Track(uri=generate_song(1))
        playlist = self.create_playlist("test")
        playlist = self.save_playlist(playlist.replace(tracks=[track]))
        path = self.playlists_dir / "test.m3u"

        contents = path.read_text()

        assert track.uri == contents.strip()

    def test_extended_playlist_contents_is_written_to_disk(self) -> None:
        track = Track(uri=generate_song(1), name="Test", length=60000)
        playlist = self.create_playlist("test")
        playlist = self.save_playlist(playlist.replace(tracks=[track]))
        path = self.playlists_dir / "test.m3u"

        m3u = path.read_text().splitlines()

        assert ["#EXTM3U", "#EXTINF:-1,Test", track.uri] == m3u

    def test_latin1_playlist_contents_is_written_to_disk(self) -> None:
        track = Track(uri=generate_song(1), name="Test\x9f", length=60000)
        playlist = self.create_playlist("test")
        playlist = self.save_playlist(playlist.replace(tracks=[track]))
        path = self.playlists_dir / "test.m3u"

        m3u = path.read_bytes().splitlines()

        track_uri = track.uri.encode()
        assert [b"#EXTM3U", b"#EXTINF:-1,Test\x9f", track_uri] == m3u

    def test_utf8_playlist_contents_is_replaced_and_written_to_disk(self) -> None:
        track = Track(uri=generate_song(1), name="Test\u07b4", length=60000)
        playlist = self.create_playlist("test")
        playlist = self.save_playlist(playlist.replace(tracks=[track]))
        path = self.playlists_dir / "test.m3u"

        m3u = path.read_bytes().splitlines()

        track_uri = track.uri.encode()
        assert [b"#EXTM3U", b"#EXTINF:-1,Test?", track_uri] == m3u

    def test_latin1_playlist_contents_is_read_from_disk(self) -> None:
        path = self.playlists_dir / "test.m3u"
        path.write_bytes("#EXTM3U\n#EXTINF:-1,Blåbær\nfile:///a\n".encode("latin-1"))

        result = self.lookup_playlist(Uri("m3u:test.m3u"))

        assert result.tracks == (Track(uri="file:///a", name="Blåbær"),)

    def test_utf8_playlist_contents_is_read_from_m3u8_file(self) -> None:
        path = self.playlists_dir / "test.m3u8"
        path.write_bytes("#EXTM3U\n#EXTINF:-1,Blåbær\nfile:///a\n".encode())

        result = self.lookup_playlist(Uri("m3u:test.m3u8"))

        assert result.tracks == (Track(uri="file:///a", name="Blåbær"),)

    def test_playlists_are_loaded_at_startup(self) -> None:
        track = Track(uri="dummy:track:path2")
        playlist = self.create_playlist("test")
        playlist = playlist.replace(tracks=[track])
        playlist = self.save_playlist(playlist)

        assert len(self.core.playlists.as_list()) == 1
        result = self.lookup_playlist(playlist.uri)
        assert playlist.uri == result.uri
        assert playlist.name == result.name
        assert track.uri == result.tracks[0].uri

    @pytest.mark.skipif(
        platform.system() == "Darwin",
        reason='macOS 10.13 raises IOError "Illegal byte sequence" on open.',
    )
    def test_load_playlist_with_nonfilesystem_encoding_of_filename(self) -> None:
        playlist_name = "øæå.m3u".encode("latin-1")
        playlist_name = playlist_name.decode(errors="surrogateescape")
        path = self.playlists_dir / playlist_name
        path.write_bytes(b"#EXTM3U\n")

        self.core.playlists.refresh()

        assert len(self.core.playlists.as_list()) == 1
        result = self.core.playlists.as_list()
        assert result[0].name == "���"

    @pytest.mark.skip(reason="Not implemented")
    def test_playlists_dir_is_created(self) -> None:
        pass

    def test_create_returns_playlist_with_name_set(self) -> None:
        playlist = self.create_playlist("test")
        assert playlist.name == "test"

    def test_create_returns_playlist_with_uri_set(self) -> None:
        playlist = self.create_playlist("test")
        assert playlist.uri

    def test_create_adds_playlist_to_playlists_collection(self) -> None:
        playlist = self.create_playlist("test")
        playlists = self.core.playlists.as_list()
        assert playlist.uri in [ref.uri for ref in playlists]

    def test_as_list_empty_to_start_with(self) -> None:
        assert len(self.core.playlists.as_list()) == 0

    def test_as_list_ignores_non_playlists(self) -> None:
        path = self.playlists_dir / "test.foo"
        path.touch()
        assert path.exists()

        self.core.playlists.refresh()

        assert len(self.core.playlists.as_list()) == 0

    def test_delete_non_existent_playlist(self) -> None:
        self.core.playlists.delete(Uri("m3u:unknown"))

    def test_delete_playlist_removes_it_from_the_collection(self) -> None:
        playlist = self.create_playlist("test")
        assert playlist == self.core.playlists.lookup(playlist.uri)

        self.core.playlists.delete(playlist.uri)

        assert self.core.playlists.lookup(playlist.uri) is None

    def test_delete_playlist_without_file(self) -> None:
        playlist = self.create_playlist("test")
        assert playlist == self.core.playlists.lookup(playlist.uri)

        path = self.playlists_dir / "test.m3u"
        assert path.exists()

        path.unlink()
        assert not path.exists()

        self.core.playlists.delete(playlist.uri)
        assert self.core.playlists.lookup(playlist.uri) is None

    def test_lookup_finds_playlist_by_uri(self) -> None:
        original_playlist = self.create_playlist("test")

        looked_up_playlist = self.lookup_playlist(original_playlist.uri)

        assert original_playlist == looked_up_playlist

    def test_lookup_on_path_outside_playlist_dir_returns_none(self) -> None:
        result = self.core.playlists.lookup(Uri("m3u:///etc/passwd"))

        assert result is None

    def test_refresh(self) -> None:
        playlist = self.create_playlist("test")
        assert playlist == self.core.playlists.lookup(playlist.uri)

        self.core.playlists.refresh()

        assert playlist == self.core.playlists.lookup(playlist.uri)

    def test_save_replaces_existing_playlist_with_updated_playlist(self) -> None:
        playlist1 = self.create_playlist("test1")
        assert playlist1 == self.core.playlists.lookup(playlist1.uri)

        playlist2 = playlist1.replace(name="test2")
        playlist2 = self.save_playlist(playlist2)
        assert self.core.playlists.lookup(playlist1.uri) is None
        assert playlist2 == self.core.playlists.lookup(playlist2.uri)

    def test_save_renames_playlist_to_name_with_dot(self) -> None:
        playlist = self.create_playlist("test")
        self.core.playlists.save(playlist.replace(tracks=[Track(uri="dummy:a")]))
        other = self.create_playlist("other")

        renamed = self.save_playlist(other.replace(name="test. 2"))

        assert renamed.name == "test. 2"
        assert renamed == self.core.playlists.lookup(renamed.uri)
        assert len(self.lookup_playlist(playlist.uri).tracks) == 1

    def test_save_with_blank_name_keeps_playlist(self) -> None:
        playlist = self.create_playlist("test")

        assert self.core.playlists.save(playlist.replace(name="  ")) is None
        assert self.lookup_playlist(playlist.uri).name == "test"

    def test_create_replaces_existing_playlist_with_updated_playlist(self) -> None:
        track = Track(uri=generate_song(1))
        playlist1 = self.create_playlist("test")
        playlist1 = self.save_playlist(playlist1.replace(tracks=[track]))
        assert playlist1 == self.core.playlists.lookup(playlist1.uri)

        playlist2 = self.create_playlist("test")
        assert playlist1.uri == playlist2.uri
        assert playlist1 != self.core.playlists.lookup(playlist1.uri)
        assert playlist2 == self.core.playlists.lookup(playlist1.uri)

    def test_save_playlist_with_new_uri(self) -> None:
        uri = "m3u:test.m3u"
        self.core.playlists.save(Playlist(uri=uri))
        path = self.playlists_dir / "test.m3u"
        assert path.exists()

    def test_save_on_path_outside_playlist_dir_returns_none(self) -> None:
        result = self.core.playlists.save(Playlist(uri="m3u:///tmp/test.m3u"))
        assert result is None

    def test_playlist_with_unknown_track(self) -> None:
        track = Track(uri="file:///dev/null")
        playlist = self.create_playlist("test")
        playlist = playlist.replace(tracks=[track])
        playlist = self.save_playlist(playlist)

        assert len(self.core.playlists.as_list()) == 1
        result = self.lookup_playlist(Uri("m3u:test.m3u"))
        assert result.uri == "m3u:test.m3u"
        assert playlist.name == result.name
        assert track.uri == result.tracks[0].uri

    def test_playlist_with_absolute_path(self) -> None:
        track = Track(uri="/tmp/test.mp3")
        filepath = pathlib.Path("/tmp/test.mp3")
        playlist = self.create_playlist("test")
        playlist = playlist.replace(tracks=[track])
        playlist = self.save_playlist(playlist)

        assert len(self.core.playlists.as_list()) == 1
        result = self.lookup_playlist(Uri("m3u:test.m3u"))
        assert result.uri == "m3u:test.m3u"
        assert playlist.name == result.name
        assert filepath.as_uri() == result.tracks[0].uri

    def test_playlist_with_relative_path(self) -> None:
        track = Track(uri="test.mp3")
        filepath = self.base_dir / "test.mp3"
        playlist = self.create_playlist("test")
        playlist = playlist.replace(tracks=[track])
        playlist = self.save_playlist(playlist)

        assert len(self.core.playlists.as_list()) == 1
        result = self.lookup_playlist(Uri("m3u:test.m3u"))
        assert result.uri == "m3u:test.m3u"
        assert playlist.name == result.name
        assert filepath.resolve().as_uri() == result.tracks[0].uri

    def test_playlist_with_pls_content(self) -> None:
        path = self.playlists_dir / "test.m3u"
        path.write_bytes(
            b"[playlist]\n"
            b"File1=test.mp3\n"
            b"File2=http://example.com/stream\n"
            b"Title2=Radio\n"
        )

        result = self.lookup_playlist(Uri("m3u:test.m3u"))

        assert result.tracks == (
            Track(uri=(self.base_dir / "test.mp3").as_uri(), name="test"),
            Track(uri="http://example.com/stream", name="Radio"),
        )

    def test_playlist_sort_order(self) -> None:
        def check_order(playlists: Iterable[Ref], names: list[str]) -> None:
            assert names == [playlist.name for playlist in playlists]

        self.create_playlist("c")
        self.create_playlist("a")
        self.create_playlist("b")

        check_order(self.core.playlists.as_list(), ["a", "b", "c"])

        self.core.playlists.refresh()

        check_order(self.core.playlists.as_list(), ["a", "b", "c"])

        playlist = self.lookup_playlist(Uri("m3u:a.m3u"))
        playlist = playlist.replace(name="d")
        playlist = self.save_playlist(playlist)

        check_order(self.core.playlists.as_list(), ["b", "c", "d"])

        self.core.playlists.delete(Uri("m3u:c.m3u"))

        check_order(self.core.playlists.as_list(), ["b", "d"])

    def test_get_items_returns_item_refs(self) -> None:
        track = Track(uri="dummy:a", name="A", length=60000)
        playlist = self.create_playlist("test")
        playlist = self.save_playlist(playlist.replace(tracks=[track]))

        item_refs = self.core.playlists.get_items(playlist.uri)

        assert item_refs is not None
        assert len(item_refs) == 1
        assert item_refs[0].type == "track"
        assert item_refs[0].uri == "dummy:a"
        assert item_refs[0].name == "A"

    def test_get_items_of_unknown_playlist_returns_none(self) -> None:
        item_refs = self.core.playlists.get_items(Uri("dummy:unknown"))

        assert item_refs is None

    def test_get_items_from_file_outside_playlist_dir_returns_none(self) -> None:
        item_refs = self.core.playlists.get_items(Uri("m3u:///etc/passwd"))

        assert item_refs is None


class TestM3UPlaylistsProviderBaseDirectory(TestM3UPlaylistsProvider):
    def setup_method(self) -> None:
        self.config_data["m3u"]["base_dir"] = pathlib.Path(tempfile.mkdtemp())
        super().setup_method()
