"""Previews: the pictures a grid or a feed shows, made ahead of it.

A preview is cached in the vault (`.longbox/cache/thumbs`) the first time it is
made, and making one reads its original — a whole cover, a page out of a zip.
On a spinning disk, a grid asking for forty at once turned forty reads into
forty seeks at once, and every tile waited on all of them. So:

- making a preview is ONE AT A TIME per library (`making`); a request whose
  preview is cached never waits for it, and the window's requests go before
  the background's;
- a tile's preview, and the one picture each entry's card wears
  (library/pictures.py), are made as soon as there is something to show: every
  write of a title offers it here (`Library._index`), and one worker makes them
  in order — a large import leaves nothing for the first look to pay;
- what was stored before that is made once per vault, after the launch has
  verified the vault (`backfill`): it can read every archive there is, so it
  steps aside for whatever the window asks the disk for (`aside`), and a pass
  cut short goes on where it stopped;
- which entries' pictures are made is the index's to say (`entry_looks_v1`), by
  the version each was made for — never the disk's, entry by entry. What the app
  closed before making, the next launch finds missing there (`owed`);
- a title's files are let go of before they are deleted, moved or replaced
  (`release`): Windows refuses the change of a file that is open.
"""
from __future__ import annotations

import logging
import os
import re
import sqlite3
import threading
import time
import uuid
from collections import Counter, OrderedDict
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import TYPE_CHECKING, Literal, NamedTuple
from urllib.parse import parse_qs, urlsplit

from .. import logs
from . import cards, pictures
from .models import TitleDoc, pages_of
from .vault import safe_id
from .versions import V_CHAPTER, cache_key, chapter_version, stills_version

if TYPE_CHECKING:
    from .service import Library

log = logging.getLogger("longbox.library")

# The width a library grid tile asks for (frontend CoverArt.vue's default `w`):
# the preview made ahead is the one the grid shows first. Changing it means
# bumping vault.PREVIEWS_VERSION, or older content keeps only the old width; an
# entry's picture made another way is another `entry_looks_vN` table besides.
TILE_W = 420
QUIET = 2.0    # seconds the background keeps off the disk after a picture is asked for
NOTE_EVERY = 40  # pictures made between two notes to the index: a commit each would be a seek each

# What a tile shows first — its own cover, the first page of an entry, or the
# frame the window cut for an episode — the entry it comes from, and the version
# it is cached under: with that, whether it is made needs no disk.
Source = tuple[Literal["cover", "page", "poster"], str, str]


class Look(NamedTuple):
    """An entry with a picture to be had: composed of its pages, or the poster
    cut for an episode — and the version that names it."""
    entry: str
    kind: Literal["pages", "poster"]
    v: str


# What cards asked for before an entry had one picture: several sizes of several
# pages, and a poster drawn again at the size it has. Nothing asks for them now.
_LEFT_OVER = re.compile(r"page-.+-(960-c1\.5-0|400-c1\.5-\d+)\.jpg|poster-.+-960\.jpg")


def tile_source(doc: TitleDoc, sidecars: dict[str, dict], covers: str) -> Source | None:
    """What a title's tile shows first, with the version it is cached under —
    read off what the index holds, so its key needs no disk."""
    own = covers.split()
    if own:
        return ("cover", "", parse_qs(urlsplit(own[0]).query).get("v", [""])[0])
    stand_ins = cards.stand_in_sources(doc, sidecars)
    if not stand_ins:
        return None
    kind, chapter_id, side = stand_ins[0]
    if kind == "poster":
        return ("poster", chapter_id, stills_version(side))
    return ("page", chapter_id, chapter_version(side))


def looks_of(doc: TitleDoc, sidecars: dict[str, dict]) -> list[Look]:
    out = []
    for c in doc.chapters:
        side = sidecars.get(safe_id(c.id))
        if not side:
            continue
        if side.get("kind") == "video":
            if side.get("poster"):
                out.append(Look(c.id, "poster", stills_version(side)))
        elif pages_of(side):
            out.append(Look(c.id, "pages", chapter_version(side)))
    return out


class LetGo(Exception):
    """The title's files are about to change: its pictures are made after."""


class Previews:
    def __init__(self, lib: Library, closing: threading.Event) -> None:
        self._lib = lib
        self._closing = closing
        self._make = threading.Lock()
        self._lock = threading.Lock()
        self._shut = threading.Condition(self._lock)  # told when a title's file is closed
        self._open: Counter[str] = Counter()  # the files read now, by title
        self._left: set[str] = set()  # titles let go of, until the change to them is over
        self._hurry = 0  # …and how many wait for that: nobody waits a turn meanwhile
        self._asking = 0  # requests waiting to make one: the background steps aside
        self._quiet = 0.0  # …and until then, for what the window is reading
        self._local = threading.local()
        self._queue: OrderedDict[str, str] = OrderedDict()  # titles to look at, by safe id
        self._noted: list[tuple[str, str, str, bytes]] = []  # made, and the index not told yet
        self._untold = False  # the index once did not take them: the pass is not done with
        self._thread: threading.Thread | None = None
        # how far the pass is — a library job in Activity (design/activity.md)
        self.state: dict[str, int | bool] = {"running": False, "paused": False, "done": 0, "total": 0}
        self._pass: int | None = None  # the thread the pass runs on

    # ---- whose turn it is ----

    def aside(self, seconds: float = QUIET) -> None:
        """The window is reading the vault: the background keeps off the disk."""
        until = time.monotonic() + seconds
        with self._lock:
            self._quiet = max(self._quiet, until)

    def _turn(self) -> None:
        while ((self._asking or time.monotonic() < self._quiet)
               and not self._hurry and not self._closing.is_set()):
            time.sleep(0.05)

    def hold(self, on: bool) -> None:
        """Put the pass on hold, or let it go on. What a write offers is made all
        the same, and the next launch starts with the pass going."""
        self.state["paused"] = on

    def _held(self) -> None:
        """Where the pass waits while it is on hold: between two pictures, with
        no file open and no turn taken."""
        while (self.state["paused"] and self._pass == threading.get_ident()
               and not self._closing.is_set()):
            self._closing.wait(0.2)

    @contextmanager
    def _reading(self, title_id: str) -> Iterator[None]:
        """Held while a file of the title is open here."""
        sid = safe_id(title_id)
        with self._lock:
            if sid in self._left and getattr(self._local, "background", False):
                raise LetGo(title_id)
            self._open[sid] += 1
        try:
            yield
        finally:
            with self._lock:
                self._open[sid] -= 1
                if not self._open[sid]:
                    del self._open[sid]
                self._shut.notify_all()

    def release(self, title_id: str) -> None:
        """Let go of a title's files before they are deleted, replaced or moved:
        nothing more of it is read ahead until that is over, and what is open is
        waited for. The caller holds the title's lock, which nothing here waits for."""
        sid = safe_id(title_id)
        with self._lock:
            self._left.add(sid)
            self._hurry += 1
            try:
                self._shut.wait_for(lambda: not self._open[sid], timeout=15)
            finally:
                self._hurry -= 1

    def _free(self, title_id: str) -> bool:
        """Whether a title's files may be read ahead. One let go of may again once
        the change is over, however it ended: it is made under the title's lock."""
        sid = safe_id(title_id)
        with self._lock:
            if sid not in self._left:
                return True
        lock = self._lib.vault.title_lock(title_id)
        if not lock.acquire(blocking=False):
            return False
        try:
            with self._lock:
                self._left.discard(sid)
        finally:
            lock.release()
        return True

    @contextmanager
    def making(self) -> Iterator[None]:
        """Held while one preview is read and made."""
        if getattr(self._local, "background", False):
            self._turn()
            with self._make:
                yield
            return
        with self._lock:
            self._asking += 1
        try:
            self._make.acquire()
        finally:
            with self._lock:
                self._asking -= 1
        try:
            yield
        finally:
            self._make.release()

    @contextmanager
    def _background(self) -> Iterator[None]:
        self._local.background = True
        try:
            yield
        finally:
            self._local.background = False

    def made(self, key: str, make: Callable[[], bytes | None]) -> bytes | None:
        """A preview the cache did not have: made in its turn and kept there —
        unless another request made it while this one waited (a grid asks for a
        tile twice). None when there is nothing to make it of."""
        with self.making():
            hit = self._lib._cached(key)
            if hit is not None:
                return hit[0]
            data = make()
            if data is None:
                return None
            cfile = self._lib._thumb_file(key)
            try:
                self._lib.vault.make_dir(cfile.parent)
            except OSError:
                return data  # a cache that cannot be written is only a miss next time
            # unique temp name: a request the lock does not cover (another
            # process on a shared vault) must not interleave into a corrupt JPEG
            tmp = cfile.with_name(f"{cfile.name}.{uuid.uuid4().hex[:8]}.tmp")
            try:
                tmp.write_bytes(data)
                os.replace(tmp, cfile)
            except OSError:
                tmp.unlink(missing_ok=True)
            return data

    # ---- an entry's picture ----

    def picture(self, title_id: str, chapter_id: str, version: str = "") -> tuple[bytes, str] | None:
        """What a chapter's card wears. With the version the URL carries, a made
        one is served by its key alone: one read, and the vault asked nothing."""
        if version and V_CHAPTER.fullmatch(version):
            hit = self._lib._cached(self._picture_key(title_id, chapter_id, version))
            if hit is not None:
                return hit
        held = self._lib.index.media_of(title_id)
        side = held[0].get(safe_id(chapter_id)) if held else None
        if not side or side.get("kind") == "video" or not pages_of(side):
            return None
        v = chapter_version(side)
        if self._lib.index.look(title_id, chapter_id) != (v, False):
            try:
                data = self._look(title_id, Look(chapter_id, "pages", v))
            except OSError as e:
                log.warning("the picture of %s/%s cannot be read: %s", title_id, chapter_id, e)
                return None
            self._start()  # the index is told behind this
            if data:
                return data, "image/jpeg"
        # nothing here decodes its pages: the window may
        return self._lib.chapter_page(title_id, chapter_id, 0, pictures.CARD[0], pictures.TALL, version)

    @staticmethod
    def _picture_key(title_id: str, chapter_id: str, version: str) -> str:
        return cache_key("card", version, safe_id(title_id), safe_id(chapter_id), pictures.CARD[0])

    def _look(self, title_id: str, look: Look) -> bytes | None:
        """One entry's picture, made unless it is, and its tiny one noted. One
        there is nothing to make of (a damaged archive, pages nothing decodes) is
        noted too, and not tried again until it changes; a disk that did not
        answer (OSError) says nothing of it."""
        vault = self._lib.vault
        if look.kind == "poster":
            self._turn()
            with self._reading(title_id):
                data = vault.chapter_frames_path(title_id, look.entry, "poster").read_bytes()
        else:
            key = self._picture_key(title_id, look.entry, look.v)

            def make() -> bytes | None:
                with self._reading(title_id):
                    path = vault.chapter_media_path(title_id, look.entry)
                    pages = pictures.read(path, key) if path is not None else []
                return pictures.card(pages)  # the archive is closed by now
            data = self.made(key, make)
        with self._lock:
            self._noted.append((title_id, look.entry, look.v, pictures.tiny(data) if data else b""))
        return data

    def _tell(self) -> None:
        """The index told what was made. What it could not be told of stays owed:
        the next launch finds the files, and tells it then."""
        with self._lock:
            rows, self._noted = self._noted, []
        try:
            if rows:
                self._lib.index.note_looks(rows)
        except sqlite3.Error as e:
            self._untold = True
            log.warning("the index could not be told of %d previews: %s", len(rows), e)

    # ---- made ahead ----

    def offer(self, title_id: str) -> None:
        """Make what this title's tile and entries show, unless it is made: the
        index has it as it now is, and is read when its turn comes."""
        sid = safe_id(title_id)
        with self._lock:
            self._queue[sid] = title_id
            self._queue.move_to_end(sid)
        self._start()

    def _start(self) -> None:
        with self._lock:
            idle = self._thread is None or not self._thread.is_alive()
            if idle and (self._queue or self._noted) and not self._closing.is_set():
                self._thread = threading.Thread(target=self._loop, name="lb-previews", daemon=True)
                self._thread.start()

    def _loop(self) -> None:
        made, started = 0, time.perf_counter()
        while True:
            # the worker leaves under the same lock `offer` starts one under, so
            # nothing offered as it goes is left without one
            with self._lock:
                if self._closing.is_set() or not (self._queue or self._noted):
                    self._thread = None
                    if made > 1:
                        log.info("previews: %d titles in %.1fs", made, time.perf_counter() - started)
                    return
                job = self._queue.popitem(last=False) if self._queue else None
            if job is None:
                self._turn()  # what a feed is making still comes in: told together
                self._tell()
                continue
            sid, title_id = job
            try:
                done = self._owing(title_id)
            except Exception:  # noqa: BLE001 — the index that did not answer once must not end the worker
                log.exception("the previews of %s could not be made", title_id)
                done = True  # it stays owed: the next launch makes them
            if done:
                made += 1
                continue
            with self._lock:
                self._queue.setdefault(sid, title_id)  # its files are being changed: after the others
            self._closing.wait(0.1)

    def _owing(self, title_id: str, made: set[str] | None = None) -> bool:
        """A title's tile and the pictures its entries lack, as the index has it
        now. False when its files are being changed: it is come back to."""
        row = self._lib.index.get(title_id)
        if row is None:
            return True  # deleted since
        doc, sides, covers = row
        source = tile_source(doc, sides, covers)
        if source is not None and not self._tile(title_id, source, made):
            return False
        looks = looks_of(doc, sides)
        have = self._lib.index.looks(title_id) if looks else {}
        for look in looks:
            self._held()
            if self._closing.is_set():
                break
            if have.get((title_id, look.entry)) != look.v and not self._made_look(title_id, look):
                return False
        return True

    def _tile(self, title_id: str, source: Source, made: set[str] | None = None) -> bool:
        with self._background():
            try:
                self._turn()
                if not self._free(title_id):
                    return False
                with self._reading(title_id):
                    self._tile_preview(title_id, source, made)
            except LetGo:
                return False
            except Exception:  # noqa: BLE001 — one unreadable title must not stop the rest
                log.exception("the tile preview of %s could not be made", title_id)
        return True

    def _made_look(self, title_id: str, look: Look) -> bool:
        with self._background():
            try:
                self._turn()
                if not self._free(title_id):
                    return False
                self._look(title_id, look)
            except LetGo:
                return False
            except Exception as e:  # noqa: BLE001 — nor one unreadable archive
                log.warning("the picture of %s/%s could not be made: %s", title_id, look.entry, e)
        if len(self._noted) >= NOTE_EVERY:
            self._tell()
        return True

    def _tile_preview(self, title_id: str, source: Source, made: set[str] | None = None) -> None:
        """Make the preview a tile shows first, unless it is made: a lookup in
        `made` (the cache listed once) or one stat — never the preview read back."""
        lib = self._lib
        kind, chapter_id, version = source
        if version:
            # the first cover's file is `cover.<ext>` (vault._cover_name): its stem is in the key
            key = (lib._cover_key(title_id, version, "cover", TILE_W) if kind == "cover"
                   else lib._frames_key(kind, title_id, chapter_id, version, TILE_W) if kind == "poster"
                   else lib._page_key(title_id, chapter_id, version, TILE_W, None, 0))
            if (f"{key}.jpg" in made) if made is not None else lib._thumb_file(key).is_file():
                return
        if kind == "cover":
            lib.cover_thumb(title_id, TILE_W)
        elif kind == "page":
            lib.chapter_page(title_id, chapter_id, 0, TILE_W)
        else:
            lib.chapter_frames(title_id, chapter_id, "poster", TILE_W)

    def _names(self) -> set[str]:
        """Every preview the cache holds — ONE listing, where a stat per title
        would be thousands of round trips to a network vault."""
        try:
            with os.scandir(self._lib._thumb_file("x").parent) as items:
                return {e.name for e in items}
        except OSError:
            return set()

    def owed(self) -> bool:
        """Whether the pass is due — said at once to whoever asks how far the
        vault's work is: this vault never had it, or the index knows of titles
        still owed some (closed before their turn, synced in, an index begun again)."""
        try:
            due = not self._closing.is_set() and (self._lib.vault.needs_previews() or self._lib.index.owes_looks())
        except Exception:  # noqa: BLE001 — a vault that stopped answering owes nothing now
            log.exception("whether the previews are made could not be read")
            due = False
        self.state["running"] = due
        return due

    def backfill(self) -> None:
        """The pictures that are not made: of every title once per vault — what
        was stored before writes made them — and of those the index knows are
        owed some since. What is made costs nothing: the cache is listed once, and
        the index says which entries have theirs. A title is read off the index
        when its turn comes, which may be hours on: it may have changed, or be
        gone. Marked done only when it went through; cut short, the next launch
        goes on from there."""
        first = self._lib.vault.needs_previews()
        self._pass = threading.get_ident()
        started = time.monotonic()
        try:
            with logs.step("one-time pass: previews" if first else "previews owed", log) as said:
                made = self._names() if first else None
                if first:  # until 3.8.0-beta.2 some page sizes were taken for damaged ones
                    self._lib.index.forget_empty_looks()
                titles = self._lib.index.unmade_looks(every=first)
                owing = sum(n for _, n in titles)
                # carried on after a restart, it says how far it is, not how much is left
                had = self._lib.index.made_looks() if first else 0
                self.state.update(running=True, done=had, total=had + owing)
                self._untold = False
                changing: list[str] = []
                for title_id, n in titles:
                    self._held()
                    if self._closing.is_set():
                        break
                    if not self._owing(title_id, made):
                        changing.append(title_id)
                    self.state["done"] += n
                for title_id in changing:  # what was being changed at its turn
                    while not self._closing.is_set() and not self._owing(title_id, made):
                        self._closing.wait(0.1)
                self._tell()
                said.append("stopped" if self._closing.is_set() else f"{owing} entries")
                if first and not self._untold and not self._closing.is_set():
                    self._sweep(made or set())
                    if not self._closing.is_set():
                        self._lib.vault.mark_previews()
                        if owing:
                            self._lib.history.add_job("previews", "previews", f"{self.state['total']} entries",
                                                      time.monotonic() - started)
        finally:
            self._pass = None
            self.state.update(running=False, paused=False)

    def _sweep(self, names: set[str]) -> None:
        """What the cards before these asked for, out of the cache."""
        for name in names:
            if _LEFT_OVER.fullmatch(name):
                self._turn()
                if self._closing.is_set():
                    return
                try:
                    self._lib._thumb_file("x").with_name(name).unlink(missing_ok=True)
                except OSError:
                    continue  # it stays: a cache file nobody asks for

    def close(self) -> None:
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=10)
        self._tell()
