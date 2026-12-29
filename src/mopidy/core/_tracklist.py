from __future__ import annotations

import logging
import random
import warnings
from collections.abc import Iterable
from typing import TYPE_CHECKING
from warnings import deprecated

from pykka.typing import proxy_method

from mopidy import exceptions
from mopidy.core import _validation as validation
from mopidy.core._state_storage import TracklistControllerState
from mopidy.models import TlTrack, Track
from mopidy.types import TracklistId

from ._listener import CoreListener

logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from mopidy.types import Query, TracklistField, Uri

    from ._actor import Core


class TracklistController:
    """Manages the queued tracks."""

    def __init__(self, core: Core) -> None:
        self.core = core
        self._next_tlid: TracklistId = TracklistId(1)
        self._tl_tracks: list[TlTrack] = []
        self._version: int = 0

        self._consume: bool = False
        self._random: bool = False
        self._shuffled: list[TlTrack] = []
        self._unplayable: list[TlTrack] = []
        self._repeat: bool = False
        self._single: bool = False

    def get_tl_tracks(self) -> list[TlTrack]:
        """Get tracklist as list of [TlTrack][mopidy.models.TlTrack]."""
        return self._tl_tracks[:]

    def get_tracks(self) -> list[Track]:
        """Get tracklist as list of [Track][mopidy.models.Track]."""
        return [tl_track.track for tl_track in self._tl_tracks]

    def get_length(self) -> int:
        """Get length of the tracklist."""
        return len(self._tl_tracks)

    def get_version(self) -> int:
        """Get the tracklist version.

        Integer which is increased every time the tracklist is changed. Is not
        reset before Mopidy is restarted.
        """
        return self._version

    def get_consume(self) -> bool:
        """Get consume mode.

        `True`
            Tracks are removed from the tracklist when they have been played.
        `False`
            Tracks are not removed from the tracklist.
        """
        return self._consume

    def set_consume(self, value: bool) -> None:
        """Set consume mode.

        `True`
            Tracks are removed from the tracklist when they have been played.
        `False`
            Tracks are not removed from the tracklist.
        """
        validation.check_boolean(value)
        if self.get_consume() != value:
            self._trigger_options_changed()
        self._consume = value

    def get_random(self) -> bool:
        """Get random mode.

        `True`
            Tracks are selected at random from the tracklist.
        `False`
            Tracks are played in the order of the tracklist.
        """
        return self._random

    def set_random(self, value: bool) -> None:
        """Set random mode.

        `True`
            Tracks are selected at random from the tracklist.
        `False`
            Tracks are played in the order of the tracklist.
        """
        validation.check_boolean(value)
        if self.get_random() != value:
            self._trigger_options_changed()
        if value:
            self._shuffled = self.get_tl_tracks()
            random.shuffle(self._shuffled)
        self._random = value

    def get_repeat(self) -> bool:
        """Get repeat mode.

        `True`
            The tracklist is played repeatedly.
        `False`
            The tracklist is played once.
        """
        return self._repeat

    def set_repeat(self, value: bool) -> None:
        """Set repeat mode.

        To repeat a single track, set both `repeat` and `single`.

        `True`
            The tracklist is played repeatedly.
        `False`
            The tracklist is played once.
        """
        validation.check_boolean(value)
        if self.get_repeat() != value:
            self._trigger_options_changed()
        self._repeat = value

    def get_single(self) -> bool:
        """Get single mode.

        `True`
            Playback is stopped after current song, unless in `repeat` mode.
        `False`
            Playback continues after current song.
        """
        return self._single

    def set_single(self, value: bool) -> None:
        """Set single mode.

        `True`
            Playback is stopped after current song, unless in `repeat` mode.
        `False`
            Playback continues after current song.
        """
        validation.check_boolean(value)
        if self.get_single() != value:
            self._trigger_options_changed()
        self._single = value

    def _trigger_options_changed(self) -> None:
        logger.debug("Triggering options changed event")
        CoreListener.send("options_changed")

    def index(
        self,
        tl_track: TlTrack | None = None,
        tlid: TracklistId | None = None,
    ) -> int | None:
        """The position of the given track in the tracklist.

        The TLID identifies the track. A *tl_track* with a TLID in the
        tracklist gives a position, also if its track is different.

        If neither *tl_track* or *tlid* is given we return the index of
        the currently playing track.

        Args:
            tl_track: The track to find the index of.
            tlid: TLID of the track to find the index of.
        """
        if tl_track is not None:
            validation.check_instance(tl_track, TlTrack)
        if tlid is not None:
            validation.check_integer(tlid, min=1)

        if tl_track is None and tlid is None:
            tl_track = self.core.playback.get_current_tl_track()

        if tl_track is not None:
            tlid = tl_track.tlid
        if tlid is not None:
            for i, candidate in enumerate(self._tl_tracks):
                if candidate.tlid == tlid:
                    return i
        return None

    def get_eot_tlid(self) -> TracklistId | None:
        """The TLID of the track that will be played after the current track.

        Not necessarily the same TLID as returned by [get_next_tlid][].
        """
        tl_track = self._get_eot_tl_track(
            reference=self.core.playback.get_current_tl_track()
        )
        return tl_track.tlid if tl_track else None

    def _get_eot_tl_track(self, reference: TlTrack | None) -> TlTrack | None:
        # Consume mode removes the track, so do not repeat it.
        if self.get_single() and self.get_repeat() and not self.get_consume():
            return reference
        if self.get_single() and not self.get_repeat():
            return None

        # Current difference between next and EOT handling is that EOT needs to
        # handle "single", with that out of the way the rest of the logic is
        # shared.
        return self._get_next_tl_track(reference=reference)

    def get_next_tlid(self) -> TracklistId | None:
        """The TLID of the next track.

        The track that will be played if calling
        [PlaybackController.next][mopidy.core.PlaybackController.next].

        For normal playback this is the next track in the tracklist. If repeat
        is enabled the next track can loop around the tracklist. When random is
        enabled this should be a random track, all tracks should be played once
        before the tracklist repeats.
        """
        tl_track = self._get_next_tl_track(
            reference=self.core.playback.get_current_tl_track()
        )
        return tl_track.tlid if tl_track else None

    def _get_next_tl_track(self, reference: TlTrack | None) -> TlTrack | None:
        if not self._tl_tracks:
            return None

        if (
            self.get_random()
            and not self._shuffled
            and (self.get_repeat() or not reference)
        ):
            logger.debug("Shuffling tracks")
            self._shuffled = self._tl_tracks[:]
            random.shuffle(self._shuffled)

        if self.get_random():
            if self._shuffled:
                return self._shuffled[0]
            return None

        next_index = self.index(tlid=reference.tlid if reference else None)
        if next_index is None:
            next_index = 0
        else:
            next_index += 1

        if self.get_repeat():
            if self.get_consume() and len(self._tl_tracks) == 1:
                return None
            next_index %= len(self._tl_tracks)
        elif next_index >= len(self._tl_tracks):
            return None

        return self._tl_tracks[next_index]

    def get_previous_tlid(self) -> TracklistId | None:
        """Returns the TLID of the previous track.

        The track that will be played if calling
        [PlaybackController.previous][mopidy.core.PlaybackController.previous].

        This is the previous track in the tracklist. For the first track, it is
        the last track if repeat is enabled, and the current track if not. If
        random is enabled, it is always the current track.
        """
        tl_track = self._get_previous_tl_track(
            reference=self.core.playback.get_current_tl_track()
        )
        return tl_track.tlid if tl_track else None

    def _get_previous_tl_track(self, reference: TlTrack | None) -> TlTrack | None:
        if self.get_random():
            return reference

        position = self.index(tlid=reference.tlid if reference else None)
        if position is None:
            return None

        if position == 0 and not self.get_repeat():
            return self._tl_tracks[0]

        # In repeat mode, position 0 gives index -1, which is the last track.
        return self._tl_tracks[position - 1]

    def add(  # noqa: C901
        self,
        tracks: Iterable[Track] | None = None,
        *,
        at_position: int | None = None,
        uris: Iterable[Uri] | None = None,
    ) -> list[TlTrack]:
        """Add tracks to the tracklist.

        If `uris` is given instead of `tracks`, the URIs are
        looked up in the library and the resulting tracks are added to the
        tracklist.

        If `at_position` is given, the tracks are inserted at the given
        position in the tracklist. If `at_position` is not given, the tracks
        are appended to the end of the tracklist.

        Triggers the
        [tracklist_changed][mopidy.core.CoreListener.tracklist_changed] event.

        Args:
            tracks: Tracks to add.
            at_position: Position in tracklist to add tracks.
            uris: List of URIs for tracks to add.
        """
        if sum(o is not None for o in [tracks, uris]) != 1:
            msg = 'Exactly one of "tracks" or "uris" must be set'
            raise ValueError(msg)

        if tracks is not None:
            validation.check_instances(tracks, Track)
        if uris is not None:
            validation.check_uris(uris)
        validation.check_integer(at_position or 0)

        if tracks:
            warnings.warn(
                "tracks argument is deprecated, use uris argument instead.",
                DeprecationWarning,
                stacklevel=2,
            )

        if tracks is None:
            tracks = []
            assert uris is not None
            track_map = self.core.library.lookup(uris=uris)
            for uri in uris:
                tracks.extend(track_map[uri])

        tl_tracks = []
        max_length = self.core._config["core"]["max_tracklist_length"]

        for track in tracks:
            if self.get_length() >= max_length:
                msg = f"Tracklist may contain at most {max_length:d} tracks."
                raise exceptions.TracklistFull(msg)

            tl_track = TlTrack(self._next_tlid, track)
            self._next_tlid = TracklistId(self._next_tlid + 1)
            if at_position is not None:
                self._tl_tracks.insert(at_position, tl_track)
                at_position += 1
            else:
                self._tl_tracks.append(tl_track)
            tl_tracks.append(tl_track)

        if tl_tracks:
            self._increase_version()

        return tl_tracks

    def clear(self) -> None:
        """Clear the tracklist.

        Triggers the
        [tracklist_changed][mopidy.core.CoreListener.tracklist_changed] event.
        """
        self._tl_tracks = []
        self._increase_version()

    def filter(self, criteria: Query[TracklistField]) -> list[TlTrack]:
        """Filter the tracklist by the given criteria.

        Each rule in the criteria consists of a model field and a list of
        values to compare it against. If the model field matches any of the
        values, it may be returned.

        Only tracks that match all the given criteria are returned.

        Examples:
            ```python
            # Returns tracks with TLIDs 1, 2, 3, or 4 (tracklist ID)
            filter({'tlid': [1, 2, 3, 4]})

            # Returns track with URIs 'xyz' or 'abc'
            filter({'uri': ['xyz', 'abc']})

            # Returns track with a matching TLIDs (1, 3 or 6) and a
            # matching URI ('xyz' or 'abc')
            filter({'tlid': [1, 3, 6], 'uri': ['xyz', 'abc']})
            ```

        Args:
            criteria: One or more rules to match by.
        """
        tlids = criteria.pop("tlid", [])
        validation.check_query(criteria, validation.TRACKLIST_FIELDS.keys())
        validation.check_instances(tlids, int)

        matches = self._tl_tracks
        for key, values in criteria.items():
            matches = [ct for ct in matches if getattr(ct.track, key) in values]
        if tlids:
            matches = [ct for ct in matches if ct.tlid in tlids]
        return matches

    def move(self, start: int, end: int, to_position: int) -> None:
        """Move the tracks in the slice `[start:end]` to `to_position`.

        Triggers the
        [tracklist_changed][mopidy.core.CoreListener.tracklist_changed] event.

        Args:
            start: Position of first track to move.
            end: Position after last track to move.
            to_position: New position for the tracks.
        """
        if start == end:
            end += 1

        tl_tracks = self._tl_tracks

        # TODO: use validation helpers?
        if start >= end:
            msg = "start must be smaller than end"
            raise AssertionError(msg)
        if start < 0:
            msg = "start must be at least zero"
            raise AssertionError(msg)
        if end > len(tl_tracks):
            msg = "end can not be larger than tracklist length"
            raise AssertionError(msg)
        if to_position < 0:
            msg = "to_position must be at least zero"
            raise AssertionError(msg)
        if to_position > len(tl_tracks):
            msg = "to_position can not be larger than tracklist length"
            raise AssertionError(msg)

        new_tl_tracks = tl_tracks[:start] + tl_tracks[end:]
        for tl_track in tl_tracks[start:end]:
            new_tl_tracks.insert(to_position, tl_track)
            to_position += 1
        self._tl_tracks = new_tl_tracks
        self._increase_version()

    def remove(self, criteria: Query[TracklistField]) -> list[TlTrack]:
        """Remove the matching tracks from the tracklist.

        Uses [filter][] to lookup the tracks to remove.

        Triggers the
        [tracklist_changed][mopidy.core.CoreListener.tracklist_changed] event.

        Returns the removed tracks.

        Args:
            criteria: One or more rules to match by.
        """
        tl_tracks = self.filter(criteria)
        removed_tlids = {tl_track.tlid for tl_track in tl_tracks}
        current_tl_track = self.core.playback.get_current_tl_track()
        current_removed = False
        next_tl_track = None
        if current_tl_track is not None and current_tl_track.tlid in removed_tlids:
            current_removed = True
            next_tl_track = self._get_next_remaining_tl_track(
                tl_track=current_tl_track,
                removed_tlids=removed_tlids,
            )
        self._tl_tracks = [
            tl_track
            for tl_track in self._tl_tracks
            if tl_track.tlid not in removed_tlids
        ]
        self._remove_from_shuffled(tl_tracks=tl_tracks)
        # If the tracklist is empty, _increase_version() stops playback.
        if current_removed and self._tl_tracks:
            self.core.playback._on_current_track_removed(next_tl_track=next_tl_track)
        self._increase_version()
        return tl_tracks

    def _get_next_remaining_tl_track(
        self,
        *,
        tl_track: TlTrack,
        removed_tlids: set[TracklistId],
    ) -> TlTrack | None:
        """The track that `next()` changes to, if it skips the removed tracks.

        Call this before the removed tracks leave the tracklist.
        """
        # In random mode, _get_next_tl_track() returns the first track in the
        # shuffled list. Remove each removed track from the shuffled list, so
        # that the loop gets a new track each time.
        candidate: TlTrack | None = tl_track
        for _ in range(len(self._tl_tracks) * 2):
            candidate = self._get_next_tl_track(reference=candidate)
            if candidate is None or candidate.tlid not in removed_tlids:
                return candidate
            self._remove_from_shuffled(tl_tracks=[candidate])
        return None

    def _remove_from_shuffled(self, *, tl_tracks: Iterable[TlTrack]) -> None:
        tlids = {tl_track.tlid for tl_track in tl_tracks}
        self._shuffled = [
            tl_track for tl_track in self._shuffled if tl_track.tlid not in tlids
        ]

    def shuffle(self, start: int | None = None, end: int | None = None) -> None:
        """Shuffle the entire tracklist, or a slice.

        If `start` and `end` is given only shuffles the slice `[start:end]`.

        Triggers the
        [tracklist_changed][mopidy.core.CoreListener.tracklist_changed] event.

        Args:
            start: Position of first track to shuffle.
            end: Position after last track to shuffle.
        """
        tl_tracks = self._tl_tracks

        # TODO: use validation helpers?
        if start is not None and end is not None and start >= end:
            msg = "start must be smaller than end"
            raise AssertionError(msg)

        if start is not None and start < 0:
            msg = "start must be at least zero"
            raise AssertionError(msg)

        if end is not None and end > len(tl_tracks):
            msg = "end can not be larger than tracklist length"
            raise AssertionError(msg)

        before = tl_tracks[: start or 0]
        shuffled = tl_tracks[start:end]
        after = tl_tracks[end or len(tl_tracks) :]
        random.shuffle(shuffled)
        self._tl_tracks = before + shuffled + after
        self._increase_version()

    def slice(self, start: int, end: int) -> list[TlTrack]:
        """Returns a slice of the tracklist.

        Limited by the given start and end positions.

        Args:
            start: Position of first track to include in slice.
            end: Position after last track to include in slice.
        """
        # TODO: validate slice?
        return self._tl_tracks[start:end]

    def _mark_playing(self, *, tl_track: TlTrack) -> None:
        """Internal method for [PlaybackController][mopidy.core.PlaybackController]."""
        if self.get_random():
            self._remove_from_shuffled(tl_tracks=[tl_track])

    def _mark_unplayable(self, *, tl_track: TlTrack | None) -> None:
        """Internal method for [PlaybackController][mopidy.core.PlaybackController]."""
        logger.warning(
            "Track is not playable: %s",
            tl_track.track.uri if tl_track else None,
        )
        if tl_track is not None:
            self._unplayable.append(tl_track)
            if self.get_random():
                self._remove_from_shuffled(tl_tracks=[tl_track])

    def _remove_unplayable(self) -> None:
        """Internal method for [PlaybackController][mopidy.core.PlaybackController]."""
        # Clear the list before remove(), because remove() can start a new
        # track change loop that marks other tracks.
        tl_tracks, self._unplayable = self._unplayable, []
        if self.get_consume() and tl_tracks:
            self.remove({"tlid": [tl_track.tlid for tl_track in tl_tracks]})

    def _mark_played(self, *, tl_track: TlTrack | None) -> bool:
        """Internal method for [PlaybackController][mopidy.core.PlaybackController]."""
        if (
            self.get_consume()
            and tl_track is not None
            and self.index(tlid=tl_track.tlid) is not None
        ):
            self.remove({"tlid": [tl_track.tlid]})
            return True
        return False

    def _save_state(self) -> TracklistControllerState:
        return TracklistControllerState(
            tl_tracks=tuple(self._tl_tracks),
            next_tlid=self._next_tlid,
            consume=self.get_consume(),
            random=self.get_random(),
            repeat=self.get_repeat(),
            single=self.get_single(),
        )

    def _load_state(
        self,
        *,
        state: TracklistControllerState,
        coverage: Iterable[str],
    ) -> None:
        if state:
            if "mode" in coverage:
                self.set_consume(state.consume)
                self.set_random(state.random)
                self.set_repeat(state.repeat)
                self.set_single(state.single)
            if "tracklist" in coverage:
                self._next_tlid = max(TracklistId(state.next_tlid), self._next_tlid)
                self._tl_tracks = list(state.tl_tracks)
                self._increase_version()

    def _increase_version(self) -> None:
        self._version += 1
        self.core.playback._on_tracklist_change()
        self._trigger_tracklist_changed()

    def _trigger_tracklist_changed(self) -> None:
        if self.get_random():
            self._shuffled = self._tl_tracks[:]
            random.shuffle(self._shuffled)
        else:
            self._shuffled = []

        logger.debug("Triggering event: tracklist_changed()")
        CoreListener.send("tracklist_changed")

    # Deprecated, remove in 5.0

    @deprecated("Use core.tracklist.get_eot_tlid()")
    def eot_track(self, tl_track: TlTrack | None) -> TlTrack | None:
        """The track that will be played after the given track.

        Not necessarily the same track as [next_track][].

        Deprecated: Use [get_eot_tlid][] instead.

        Args:
            tl_track: The reference track.
        """
        if tl_track is not None:
            validation.check_instance(tl_track, TlTrack)
        return self._get_eot_tl_track(reference=tl_track)

    @deprecated("Use core.tracklist.get_next_tlid()")
    def next_track(self, tl_track: TlTrack | None) -> TlTrack | None:
        """The track that will be played if calling next.

        Calls [PlaybackController.next][mopidy.core.PlaybackController.next].

        For normal playback this is the next track in the tracklist. If repeat
        is enabled the next track can loop around the tracklist. When random is
        enabled this should be a random track, all tracks should be played once
        before the tracklist repeats.

        Deprecated: Use [get_next_tlid][] instead.

        Args:
            tl_track: The reference track.
        """
        if tl_track is not None:
            validation.check_instance(tl_track, TlTrack)
        return self._get_next_tl_track(reference=tl_track)

    @deprecated("Use core.tracklist.get_previous_tlid()")
    def previous_track(self, tl_track: TlTrack | None) -> TlTrack | None:
        """Returns the track that will be played if calling previous.

        Calls [PlaybackController.previous][mopidy.core.PlaybackController.previous].

        This is the track before the reference track in the tracklist. For the
        first track, it is the last track if repeat is enabled, and the
        reference track if not. If random is enabled, it is always the
        reference track.

        Deprecated: Use [get_previous_tlid][] instead.

        Args:
            tl_track: The reference track.
        """
        if tl_track is not None:
            validation.check_instance(tl_track, TlTrack)
        return self._get_previous_tl_track(reference=tl_track)


class TracklistControllerProxy:
    get_tl_tracks = proxy_method(TracklistController.get_tl_tracks)
    get_tracks = proxy_method(TracklistController.get_tracks)
    get_length = proxy_method(TracklistController.get_length)
    get_version = proxy_method(TracklistController.get_version)
    get_consume = proxy_method(TracklistController.get_consume)
    set_consume = proxy_method(TracklistController.set_consume)
    get_random = proxy_method(TracklistController.get_random)
    set_random = proxy_method(TracklistController.set_random)
    get_repeat = proxy_method(TracklistController.get_repeat)
    set_repeat = proxy_method(TracklistController.set_repeat)
    get_single = proxy_method(TracklistController.get_single)
    set_single = proxy_method(TracklistController.set_single)
    index = proxy_method(TracklistController.index)
    get_eot_tlid = proxy_method(TracklistController.get_eot_tlid)
    get_next_tlid = proxy_method(TracklistController.get_next_tlid)
    get_previous_tlid = proxy_method(TracklistController.get_previous_tlid)
    add = proxy_method(TracklistController.add)
    clear = proxy_method(TracklistController.clear)
    filter = proxy_method(TracklistController.filter)
    move = proxy_method(TracklistController.move)
    remove = proxy_method(TracklistController.remove)
    shuffle = proxy_method(TracklistController.shuffle)
    slice = proxy_method(TracklistController.slice)

    # Deprecated, remove in 5.0
    eot_track = proxy_method(TracklistController.eot_track)  # ty: ignore[deprecated]
    next_track = proxy_method(TracklistController.next_track)  # ty: ignore[deprecated]
    previous_track = proxy_method(TracklistController.previous_track)  # ty: ignore[deprecated]
