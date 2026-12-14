"""The on-disk vault — the source of truth (design/state-model.md §8).

Layout: one directory per title, on the shelf of its type:

    <root>/<shelf>/<title-id>/title.json    the layered document
    <root>/<shelf>/<title-id>/cover.<ext>   cover bytes; more covers as cover-2, cover-3…
    <root>/<shelf>/<title-id>/chapters/     chapter media (<id>.zip or the episode's own
                                            file) beside its <id>.json sidecar

Writes are atomic (`tmp → rename`) and serialized per title, so a meta commit and
a user-layer write-through can never interleave and roll each other back. The
SQLite index is a rebuildable cache over these files; deleting it never loses
content.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import threading
import time
import uuid
import zipfile
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from . import faststart, media, subtitles
from .migrations import CURRENT_SCHEMA, migrate
from .models import CustomFieldDef, DraftIn, TitleDoc, UserPatch

_SAFE_ID = re.compile(r"[^a-z0-9._-]+")


class UnreadableDocument(RuntimeError):
    """A vault-level document this build cannot read or must not write."""


class NewerDocument(UnreadableDocument):
    """A title document a newer build wrote: read, never written — it may hold
    what this build would drop, on a vault that build still opens."""


class ShelfMoveError(RuntimeError):
    """A type change whose folder could not move to its shelf — the title stays
    where it was, unchanged."""


class VaultGone(OSError):
    """The folder is no longer the vault that was opened: a drive that dropped,
    an emptied mount point, another share under the same letter."""


# The vault's identity and its one-time migration markers. A folder that holds
# one is a vault; so is one an older build left with only its index.
VAULT_FILE = "vault.json"
# The app's own working files inside the vault (design/vault-home.md): the
# browser's profile, transfers, caches. A dot name, so it is never a shelf.
APP_DIR = ".longbox"
# Where the shell writes a transfer until it is done.
PARTIAL_DIR = f"{APP_DIR}/partial-downloads"


def is_vault(root: Path) -> bool:
    return (root / VAULT_FILE).is_file() or (root / "index.db").is_file()


_Item = TypeVar("_Item", bound=BaseModel)

# The least a file stamp can move and still read as moved everywhere a vault
# may live: FAT keeps two seconds, many shares round to one.
_STAMP_STEP_NS = 2_000_000_000

# Keyed by the document's PATH, not held per Vault: a library switched away and
# back within its close delay is two Vault objects over one directory, and their
# writes to the same document must still take turns.
_DOC_LOCKS: dict[str, threading.Lock] = defaultdict(threading.Lock)
_DOC_LOCKS_GUARD = threading.Lock()


def _doc_lock(path: Path) -> threading.Lock:
    with _DOC_LOCKS_GUARD:
        return _DOC_LOCKS[os.path.normcase(os.path.abspath(path))]


def _unlink_stubborn(path: Path, tries: int = 5) -> None:
    """Delete a file Windows may still be holding.

    A stream that just ended releases its handle a moment later, so a short
    retry turns the common case — deleting the episode you were watching — from
    a failure into a pause. What does NOT go away is reported as itself, not as
    a traceback out of the API."""
    for attempt in range(tries):
        try:
            path.unlink(missing_ok=True)
            return
        except PermissionError:
            if attempt == tries - 1:
                raise media.MediaInUseError(path.name)
            time.sleep(0.12)

# The stills an episode can carry, cut by the window (frames.ts) and kept in the
# vault beside the media. They live in the chapters directory next to the file
# they came from, so nothing here may ever be mistaken for the media itself.
FRAME_KINDS = ("poster", "sheet")
# The copy the window plays when it cannot play the episode as stored
# (library/copies.py) — beside the original, which it never replaces.
COPY_SUFFIX = ".play.mp4"


def derived_owner(name: str) -> str | None:
    """The episode stem a DERIVED file belongs to — a still, a subtitle, the
    playable copy — or None for anything else. They all live beside the media,
    and none of them may ever be taken for it."""
    for k in FRAME_KINDS:
        if name.endswith(f".{k}.jpg"):
            return name[: -len(f".{k}.jpg")]
    if name.endswith(COPY_SUFFIX):
        return name[: -len(COPY_SUFFIX)]
    return subtitles.owner_stem(name)

# Ukrainian/Russian Cyrillic → Latin, so a Cyrillic title gets a readable slug.
_CYR = {
    "а": "a", "б": "b", "в": "v", "г": "h", "ґ": "g", "д": "d", "е": "e", "є": "ie",
    "ж": "zh", "з": "z", "и": "y", "і": "i", "ї": "i", "й": "i", "к": "k", "л": "l",
    "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
    "ф": "f", "х": "kh", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "shch", "ь": "",
    "ю": "iu", "я": "ia", "ъ": "", "ы": "y", "э": "e", "ё": "e",
}

_COVER_EXTS = ("jpg", "jpeg", "png", "webp", "gif", "avif")

# A title may wear several covers. The first keeps the name every vault already
# writes (`cover.<ext>`); the rest are `cover-2.<ext>` … so the ORDER is the file
# names themselves — it survives a rebuild without a word in the document, and a
# vault written by an older build reads back as a one-cover title.
MAX_COVERS = 8
_COVER_RE = re.compile(r"cover(?:-([2-9]|[1-9]\d+))?\.([a-z0-9]+)$")


def _cover_slots(names: Iterable[str]) -> dict[int, str]:
    """The cover files among one title directory's entries, keyed by the SLOT
    each one occupies and at most one per slot — the same precedence every
    reader applies, so a scan and a serve can never disagree about which file is
    the cover. The keys are the slots the names actually claim, not positions:
    slot 1 can be missing while slot 2 is there, and a write that treated "how
    many there are" as "the next free one" would land on top of it."""
    by_slot: dict[int, dict[str, str]] = defaultdict(dict)
    for name in names:
        m = _COVER_RE.fullmatch(name.lower())
        if m is None or m.group(2) not in _COVER_EXTS:
            continue
        slot = int(m.group(1) or 1) - 1
        if slot < MAX_COVERS:
            by_slot[slot][m.group(2)] = name
    out: dict[int, str] = {}
    for slot in sorted(by_slot):
        for ext in _COVER_EXTS:
            if ext in by_slot[slot]:
                out[slot] = by_slot[slot][ext]
                break
    return out


def _cover_name(slot: int, ext: str) -> str:
    return f"cover.{ext}" if slot == 0 else f"cover-{slot + 1}.{ext}"


# What one `scan()` entry carries: the document's mtime, the chapter directory's
# mtime, and (name, mtime, size) per cover — everything a listing is versioned by.
CoverStamps = tuple[int, int, tuple[tuple[str, int, int], ...]]

# Bump when the archive-normalization pass learns something new — every vault
# then earns exactly ONE more sweep.
NORMALIZE_VERSION = 1
# The same for the stored-episode pass. 2: an episode is described by what it
# holds — an mkv of web codecs plays, and a WebM's index is not at its tail.
# 3: the picture's profile is read (an mp4's HEVC, any mkv's H.264 or HEVC), and
# one a browser does not decode — Range Extensions, High 10 — does not play.
# 4: an mkv's PCM sound is told apart by kind, and the little-endian kind plays.
FASTSTART_VERSION = 4
# The same for the pass that makes every title's tile preview (library/previews.py)
# — content stored before writes made them. Bump with the tile width.
PREVIEWS_VERSION = 1


def _translit(s: str) -> str:
    return "".join(_CYR.get(c, c) for c in s)


def safe_id(raw: str) -> str:
    """A filesystem-safe id derived from a title/slug. Cyrillic is transliterated;
    scripts we can't transliterate (CJK, …) fall back to a stable short hash so
    distinct titles don't all collide on the same slug."""
    slug = _SAFE_ID.sub("-", _translit(raw.strip().lower())).strip("-.")
    if slug:
        return slug
    return "t-" + hashlib.sha1(raw.strip().encode("utf-8")).hexdigest()[:10]


# The vault's own folders that a file manager must show — a dot name is hidden
# on a share that hides dot files. They sit beside the shelves and are never
# one: a type that would take such a name gets a shelf of its own.
DOWNLOADS_DIR = "downloads"
VAULT_FOLDERS = {DOWNLOADS_DIR}


def not_a_shelf(name: str) -> bool:
    """The vault's own folders: a dot name (safe_id strips it) or one of VAULT_FOLDERS."""
    return name.startswith(".") or name in VAULT_FOLDERS


def type_dir_name(type_str: str) -> str:
    """The per-TYPE shelf a title lives on: `<root>/<type-dir>/<title-id>/`.
    Typeless titles land in `other`."""
    t = (type_str or "").strip().lower()
    name = safe_id(t) if t else "other"
    return f"{name}-shelf" if name in VAULT_FOLDERS else name


def _atomic_write(path: Path, data: bytes) -> None:
    tmp = media.tmp_path(path)
    tmp.write_bytes(data)
    try:
        media.replace_atomically(tmp, path)
    except BaseException:
        # only a rename that never happened leaves the scratch file behind — and
        # deleting a name that is already gone is a round trip per write for nothing
        tmp.unlink(missing_ok=True)
        raise


class Vault:
    def __init__(self, root: Path) -> None:
        """Opens a vault that exists. Nothing here makes its root: only the
        launcher creates a vault, so a path whose drive is gone fails instead of
        a new vault appearing wherever the path now leads."""
        self.root = root
        if not root.is_dir():
            raise VaultGone(f"{root} is not there")
        # documents' bytes as last read, by the stamp of the file they came from
        self._docs: dict[str, tuple[tuple[int, int, int], bytes]] = {}
        # what the watchdog compares against: another folder at the same path is
        # not this vault, however much it looks like one
        self.id: str = self._identity()
        # One serialized write point per title (state-model §8): FastAPI runs sync
        # endpoints on a threadpool, so a commit and a write-through may race.
        # RLock so a service-level critical section (title_lock) can call the
        # locking vault methods it is composed of without deadlocking.
        self._locks: dict[str, threading.RLock] = defaultdict(threading.RLock)
        self._locks_guard = threading.Lock()
        self._authors_lock = threading.Lock()
        self._fields_lock = threading.Lock()
        # title-id → type-dir name (the shelf the title currently sits on)
        self._loc: dict[str, str] = {}
        # Asked before an episode's file is deleted, replaced or moved (a whole
        # title's when the chapter is None): whatever holds one open — a playable
        # copy's ffmpeg (library/copies.py) — lets go first. On Windows a file held
        # without delete-sharing makes the change fail half-way through.
        self.let_go: Callable[[str, str | None], None] = lambda title_id, chapter_id: None
        self._migrate_flat_layout()
        # NOTE: normalize_chapter_archives() is NOT called here — it is a ONE-TIME
        # migration per vault (the Library runs it in the background when the
        # marker below says this vault hasn't had it yet), never a startup chore.

    # ---- the library's own fields ----
    #
    # Field definitions describe THIS library's data, so they live with the data
    # and travel with it — not in the app config, which stays behind when the
    # library path changes or the vault moves to another machine.

    def _fields_path(self) -> Path:
        return self.root / "fields.json"

    def custom_fields(self) -> list[CustomFieldDef]:
        """User-defined fields, or none if this vault never had any."""
        p = self._fields_path()
        if not p.is_file():
            return []
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        out: list[CustomFieldDef] = []
        for item in raw.get("fields") or []:
            try:
                out.append(CustomFieldDef.model_validate(item))
            except ValueError:
                continue  # one broken definition must not cost the others
        return out

    def save_custom_fields(self, defs: list[CustomFieldDef]) -> None:
        with self._fields_lock:
            payload = {"schema": 1, "fields": [d.model_dump() for d in defs]}
            _atomic_write(self._fields_path(),
                          json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8"))

    # ---- the library's own documents (recipes.json, sources.json) ----
    #
    # What the library knows about the sites it was built from, and how its owner
    # arranged them, travel with the vault like its fields do.
    #
    # "There is none" is the ONLY answer a read gives without the document: a
    # client told "nothing saved" builds its next write on that, and the write
    # replaces what is there. So a document that cannot be parsed raises, a read
    # that failed (a network share that blinked) raises as itself, and a document
    # from a NEWER build is read but never written — it may hold what this build
    # would drop, on a vault that build still opens.

    def read_doc(self, name: str) -> dict:
        """A vault document, read off the disk again only when its file changed:
        one stat, where reading it was a transfer off what may be a network
        disk (a hovered chip reads a vocabulary's pages, a page load the
        rules). The stamp names the file itself — an atomic rewrite is a new
        one. Taken under the document's lock, so a write in between can never
        leave the older bytes kept as current. Each caller parses its own copy."""
        path = self.root / name
        with _doc_lock(path):
            data = self._doc_bytes(name, fresh=False)
        return self._parse_doc(name, data)

    def _doc_bytes(self, name: str, *, fresh: bool) -> bytes | None:
        """Under the document's lock: its bytes (None when absent). `fresh`
        reads the disk whatever is kept — what a write builds on, so an edit
        made outside the app is never written over from a kept copy."""
        path = self.root / name
        try:
            st = path.stat()
        except FileNotFoundError:
            self._docs.pop(name, None)
            return None
        stamp = (st.st_mtime_ns, st.st_size, st.st_ino)
        held = self._docs.get(name)
        if not fresh and held is not None and held[0] == stamp:
            return held[1]
        try:
            data = path.read_bytes()
        except FileNotFoundError:
            self._docs.pop(name, None)
            return None
        self._docs[name] = (stamp, data)
        return data

    @staticmethod
    def _parse_doc(name: str, data: bytes | None) -> dict:
        if data is None:
            return {}
        try:
            raw = json.loads(data.decode("utf-8"))
        except ValueError as e:
            raise UnreadableDocument(f"{name} cannot be read ({e}) — fix or move it aside") from e
        if not isinstance(raw, dict):
            raise UnreadableDocument(f"{name} is not a JSON object — fix or move it aside")
        return raw

    @staticmethod
    def doc_items(doc: dict, name: str, key: str, model: type[_Item], what: str, *,
                  schema: int) -> list[_Item]:
        """The `key` list of a vault document, each item read as `model` — or
        UnreadableDocument: a newer build's document, a shape this build cannot
        read, or ONE item it cannot. Acting on the rest would act on half of
        what the owner wrote: a rule list missing the rule that was there to
        catch something lets exactly that through."""
        got = doc.get("schema", schema)
        if not isinstance(got, int) or got > schema:
            raise UnreadableDocument(f"{name} was written by a newer longbox — this one does not use it")
        raw = doc.get(key, [])
        if not isinstance(raw, list):
            raise UnreadableDocument(f"{name} holds {key} in a shape this build cannot read")
        try:
            return [model.model_validate(r) for r in raw]
        except ValidationError as e:
            raise UnreadableDocument(f"{name} holds {what} this build cannot read") from e

    @contextmanager
    def doc_transaction(self, name: str, *, schema: int) -> Iterator[dict]:
        """Load → mutate → save one root document as a single serialized step.

        `schema` is the shape THIS document is written in — each document keeps
        its own number, beside the store that owns it, and ANY change to its
        shape bumps it. An older build refuses to write a document only because
        it carries a bigger number than it knows; one document's change never
        locks an older build out of the others."""
        path = self.root / name
        with _doc_lock(path):
            doc = self._parse_doc(name, self._doc_bytes(name, fresh=True))
            got = doc.get("schema", schema)
            if not isinstance(got, int) or got > schema:
                raise UnreadableDocument(f"{name} was written by a newer longbox — "
                                         "this one reads it but does not change it")
            yield doc
            doc["schema"] = schema
            # a document read as absent from an emptied mount point must not be
            # written there as a fresh one (make_dir says why)
            if not (self.root / VAULT_FILE).is_file():
                raise VaultGone(f"{self.root} is no longer the vault — {name} is not written")
            self.make_dir(path.parent)
            self._docs.pop(name, None)
            _atomic_write(path, json.dumps(doc, ensure_ascii=False, indent=2).encode("utf-8"))

    # ---- the per-type layout ----

    def _migrate_flat_layout(self) -> None:
        """One-time migration: legacy `<root>/<id>/` directories move onto
        their type shelf `<root>/<type-dir>/<id>/` (typeless → other)."""
        for p in list(self.root.iterdir()):
            if not p.is_dir() or not (p / "title.json").is_file():
                continue
            try:
                doc = TitleDoc.model_validate_json((p / "title.json").read_text(encoding="utf-8"))
                shelf = type_dir_name(doc.meta.type)
            except Exception:  # noqa: BLE001 — an unreadable doc still gets a home
                shelf = "other"
            dest = self.root / shelf / p.name
            if dest.exists():
                continue  # freak collision — leave the legacy dir in place
            try:
                src = p
                if p.name == shelf:
                    # a legacy title dir NAMED like its own shelf ("manga" of
                    # type manga) — moving it into itself would fail; step aside
                    src = self.root / (p.name + ".lb-migrating")
                    p.rename(src)
                self.make_dir(dest.parent)
                os.rename(src, dest)  # one volume — and a refused rename leaves it whole
                self._loc[p.name] = shelf
            except OSError:
                continue  # a stuck legacy dir must never block startup

    def _scan_one(self, path: str) -> CoverStamps | None:
        """One title directory read as a single listing: the document's mtime,
        the chapter directory's mtime, and every cover with its mtime and size
        (a version built on the timestamp alone can repeat)."""
        doc_at = ch_at = 0
        covers: dict[str, tuple[str, int, int]] = {}
        try:
            with os.scandir(path) as items:
                for it in items:
                    name = it.name.lower()
                    if name == "title.json":
                        doc_at = it.stat().st_mtime_ns
                    elif name == "chapters" and it.is_dir():
                        ch_at = it.stat().st_mtime_ns
                    elif name.startswith("cover") and it.is_file():
                        # is_file() so a scan and a serve pick the same set: the
                        # serve side lists files, and a stamp only one of them
                        # sees would make this title stale on every launch
                        st = it.stat()
                        covers[it.name] = (it.name, st.st_mtime_ns, st.st_size)
        except OSError:
            return None
        if not doc_at:
            return None
        slots = _cover_slots(covers)
        return (doc_at, ch_at, tuple(covers[slots[n]] for n in sorted(slots)))

    def scan(self) -> dict[str, CoverStamps]:
        """Every title in the vault with the stamps a listing needs, in ONE
        directory pass. A scandir entry already carries its stat data, so this
        costs one round trip per directory instead of three per title — the
        difference between "instant" and "ten seconds" on a network vault."""
        out: dict[str, CoverStamps] = {}
        try:
            shelves = list(os.scandir(self.root))
        except OSError:
            return out
        for shelf in shelves:
            # the vault's own folders (the value pages, the downloads) sit
            # beside the shelves and are never one
            if not shelf.is_dir() or not_a_shelf(shelf.name):
                continue
            legacy = self._scan_one(shelf.path)  # an unmigrated title dir on the root
            if legacy is not None:
                out[shelf.name] = legacy
                continue
            try:
                with os.scandir(shelf.path) as titles:
                    for t in titles:
                        if not t.is_dir():
                            continue
                        got = self._scan_one(t.path)
                        if got is not None:
                            out[t.name] = got
                            self._loc[t.name] = shelf.name
            except OSError:
                continue
        return out

    def _find(self, sid: str) -> Path | None:
        """The title's CURRENT directory, wherever its shelf is."""
        shelf = self._loc.get(sid)
        if shelf and (self.root / shelf / sid / "title.json").is_file():
            return self.root / shelf / sid
        for td in self.root.iterdir():
            if td.is_dir() and not not_a_shelf(td.name) and (td / sid / "title.json").is_file():
                self._loc[sid] = td.name
                return td / sid
        if (self.root / sid / "title.json").is_file():
            return self.root / sid  # unmigrated legacy leftover
        return None

    def _relocate_for_type(self, sid: str, type_str: str) -> None:
        """Make the title live on the shelf its TYPE dictates — a type change
        physically moves the directory (and sweeps the emptied shelf).

        A RENAME, never a copy: shelves are folders of one vault, so one volume.
        Windows refuses to rename a folder while a file in it is open — the
        episode playing in the window — and a move that then copies everything
        and deletes the original stops at that file, leaving the title in two
        places at once. Refused, the title stays exactly where it was."""
        target = type_dir_name(type_str)
        cur = self._find(sid)
        if cur is None:
            self._loc[sid] = target
            return
        if cur.parent == self.root / target:
            self._loc[sid] = target
            return
        dest = self.root / target / sid
        if dest.exists():
            self._loc[sid] = cur.parent.name if cur.parent != self.root else "other"
            return
        made = not dest.parent.exists()
        self.make_dir(dest.parent)
        old_parent = cur.parent
        self.let_go(sid, None)
        try:
            os.rename(cur, dest)
        except OSError as e:
            if made:
                try:
                    dest.parent.rmdir()  # a shelf made for this move holds nothing
                except OSError:
                    pass
            if isinstance(e, PermissionError):
                raise media.MediaInUseError(cur.name) from e
            # another volume under the shelf (a junction, a mount), a name taken
            # meanwhile: refused, and said so — never half a move
            raise ShelfMoveError(f"{cur.name} could not move to the {target} shelf: {e.strerror or e}") from e
        self._loc[sid] = target
        try:
            if old_parent != self.root and not any(old_parent.iterdir()):
                old_parent.rmdir()
        except OSError:
            pass

    def _lock(self, title_id: str) -> threading.RLock:
        # keyed by safe_id — the same key the filesystem uses, so two spellings
        # of one id can never write the same title.json under different locks
        with self._locks_guard:
            return self._locks[safe_id(title_id)]

    def title_lock(self, title_id: str) -> threading.RLock:
        """The title's write lock, for service-level load→mutate→commit
        sequences that must be ONE critical section (reentrant, so the locking
        vault methods inside still work)."""
        return self._lock(title_id)

    def title_dir(self, title_id: str) -> Path | None:
        """Where the title lives on disk now; None when it is not in the vault."""
        return self._find(safe_id(title_id))

    def _dir(self, title_id: str) -> Path:
        sid = safe_id(title_id)
        found = self._find(sid)
        return found if found is not None else self.root / self._loc.get(sid, "other") / sid

    def _dir_fast(self, title_id: str) -> Path:
        """Where the title's directory is according to the location cache, with
        NO verifying stat. For callers whose next act is a stat anyway: on a
        network vault that verification doubles the round trips, and a stale
        cache entry simply surfaces as the OSError those callers already
        handle."""
        sid = safe_id(title_id)
        shelf = self._loc.get(sid)
        return self.root / shelf / sid if shelf else self._dir(title_id)

    def _doc_path(self, title_id: str) -> Path:
        return self._dir(title_id) / "title.json"

    # ---- documents ----

    def exists(self, title_id: str) -> bool:
        return self._doc_path(title_id).is_file()

    def load(self, title_id: str) -> TitleDoc | None:
        """The title's document, upgraded to the shape this build writes. The
        upgrade happens on the way IN and is not written back here — the next
        commit persists it, so a read never touches the user's files."""
        path = self._doc_path(title_id)
        if not path.is_file():
            return None
        raw = json.loads(path.read_text(encoding="utf-8"))
        raw, _ = migrate(raw)
        return TitleDoc.model_validate(raw)

    def touched_at(self, title_id: str) -> int:
        """When the title's document was last written — the recency the library's
        default sort means (a rebuilt cache must not reorder the shelf)."""
        try:
            return (self._dir_fast(title_id) / "title.json").stat().st_mtime_ns
        except OSError:
            return 0

    def title_dirs(self, unchanged: dict[str, int] | None = None,
                   held: dict[str, str] | None = None) -> tuple[set[str], bool, int]:
        """Every title directory's name from ONE listing per shelf — no title
        opened, no stat per title: what a quiet launch checks — and how many
        shelves it listed. A shelf whose folder is at the time `unchanged` holds
        for it is not listed (library/session.py): its titles are the ones
        `held` (title id → shelf) puts on it. `complete` is False when a shelf
        could not be listed (a blink of the share is not a shelf emptied)."""
        ids: set[str] = set()
        try:
            shelves = list(os.scandir(self.root))
        except OSError:
            return ids, False, 0
        complete, listed = True, 0
        for shelf in shelves:
            if not shelf.is_dir() or not_a_shelf(shelf.name):
                continue
            if os.path.isfile(os.path.join(shelf.path, "title.json")):
                ids.add(shelf.name)  # an unmigrated title on the root, not a shelf
                continue
            try:  # asked of the folder itself: NTFS updates the copy a listing carries lazily
                same = bool(unchanged) and unchanged.get(shelf.name) == os.stat(shelf.path).st_mtime_ns
            except OSError:
                same = False
            if same:
                kept = {tid: on for tid, on in (held or {}).items() if on == shelf.name}
                ids.update(kept)
                self._loc.update(kept)
                continue
            listed += 1
            try:
                with os.scandir(shelf.path) as titles:
                    for t in titles:
                        if not t.is_dir():
                            continue
                        if t.name in ids:
                            self._loc.pop(t.name, None)  # on two shelves: _find decides
                        else:
                            self._loc[t.name] = shelf.name
                        ids.add(t.name)
            except OSError:
                complete = False
        return ids, complete, listed

    def list_ids(self) -> list[str]:
        """Every title on the shelves: a folder holding a title.json."""
        return sorted(sid for sid in self.title_dirs()[0] if self._find(sid) is not None)

    def _save(self, title_id: str, doc: TitleDoc) -> None:
        if doc.schema_version > CURRENT_SCHEMA:
            raise NewerDocument(f"{title_id} was written by a newer longbox — this one only reads it")
        self.make_dir(self._dir(title_id))
        payload = doc.model_dump_json(indent=2, by_alias=True).encode("utf-8")
        _atomic_write(self._doc_path(title_id), payload)

    def save_meta_value(self, title_id: str, apply) -> TitleDoc | None:
        """Change the meta layer in place, under the lock, leaving every other
        layer alone. For maintenance that edits stored VALUES rather than
        committing a draft — a retype has no draft and must not go near the user
        layer or the chapter rows.

        `apply` receives the loaded document and may return False to say the
        change was not needed after all, which is how a caller decides from the
        value it finds UNDER THE LOCK without reading the document twice."""
        with self._lock(title_id):
            doc = self.load(title_id)
            if doc is None:
                return None
            # a falsy return means the value was already what it should be, and
            # rewriting a title.json to change nothing is a write nobody asked for
            if apply(doc) is False:
                return None
            self._save(title_id, doc)
            return doc

    def rewrite_in_place(self, title_id: str, apply: Callable[[TitleDoc], object],
                         ) -> tuple[TitleDoc, object, int, int] | None:
        """The BULK path: change one title's document with as few round trips as
        a vault allows — one open (the stat comes off the handle), one atomic
        write — and move its stamp by the minimum step rather than to "now": a
        bulk change is maintenance, and the shelf's "updated" order must hold.

        `apply` mutates the document and returns what it changed; a falsy
        result writes nothing. A change of type moves the title onto its new
        shelf FIRST, by a rename within the vault — if that is refused nothing
        is written, and nothing is ever copied. A document a newer build wrote
        is refused: rewriting it would drop what this build does not know.

        Returns (doc, what apply returned, the stamp written, the stamp read),
        or None when the title is gone or nothing changed."""
        with self._lock(title_id):
            sid = safe_id(title_id)
            path = self._dir_fast(title_id) / "title.json"
            try:
                with open(path, "rb") as f:
                    data, st = f.read(), os.fstat(f.fileno())
            except FileNotFoundError:
                path = self._doc_path(title_id)  # the location cache was stale
                try:
                    with open(path, "rb") as f:
                        data, st = f.read(), os.fstat(f.fileno())
                except FileNotFoundError:
                    return None
            raw = json.loads(data.decode("utf-8"))
            if isinstance(raw.get("schema"), int) and raw["schema"] > CURRENT_SCHEMA:
                raise NewerDocument(f"{title_id} was written by a newer longbox")
            raw, _ = migrate(raw)
            doc = TitleDoc.model_validate(raw)
            shelf = type_dir_name(doc.meta.type)
            result = apply(doc)
            if not result:
                return None
            target = type_dir_name(doc.meta.type)
            if target != shelf:
                path = self._move_title(sid, target) / "title.json"
            _atomic_write(path, doc.model_dump_json(indent=2, by_alias=True).encode("utf-8"))
            stamp = st.st_mtime_ns + _STAMP_STEP_NS
            try:
                os.utime(path, ns=(st.st_atime_ns, stamp))
            except OSError:
                stamp = path.stat().st_mtime_ns  # the write landed; only the order moves
            return doc, result, stamp, st.st_mtime_ns

    def _move_title(self, sid: str, shelf: str) -> Path:
        """Put a title on a shelf by renaming its directory — the bulk path's
        move, which never falls back to copying: a rename the filesystem refuses
        (a file held open) raises, and the title stays where it was."""
        cur = self._find(sid)
        if cur is None:
            raise FileNotFoundError(sid)
        dest = self.root / shelf / sid
        if cur == dest:
            self._loc[sid] = shelf
            return dest
        if dest.exists():
            raise FileExistsError(f"{shelf}/{sid} already exists")
        self.make_dir(dest.parent)
        self.let_go(sid, None)
        os.rename(cur, dest)
        self._loc[sid] = shelf
        try:
            if cur.parent != self.root and not any(cur.parent.iterdir()):
                cur.parent.rmdir()
        except OSError:
            pass
        return dest

    def rename_shelf(self, old: str, new: str, title_ids: Iterable[str]) -> bool:
        """Move a whole shelf at once: ONE directory rename, however many titles
        sit on it. `title_ids` are the titles on it, whose locks are held across
        the rename so no write lands in a directory that is moving. Refused
        (False) when the target shelf already exists, when the shelf holds a
        directory these ids do not name (a title the index has not seen yet — it
        would move without its type changing), or when the filesystem says no;
        then the titles move one by one."""
        src, dst = self.root / old, self.root / new
        if old == new or not src.is_dir() or dst.exists():
            return False
        with ExitStack() as held:
            ids = sorted(title_ids)
            for tid in ids:
                held.enter_context(self._lock(tid))
            try:
                with os.scandir(src) as entries:
                    children = {e.name for e in entries if e.is_dir()}
                if not children <= {safe_id(t) for t in ids}:
                    return False
                for tid in ids:
                    self.let_go(tid, None)
                os.rename(src, dst)
            except OSError:
                return False
            for sid, shelf in list(self._loc.items()):
                if shelf == old:
                    self._loc[sid] = new
        return True

    def commit_meta(self, title_id: str, draft: DraftIn, *, create: bool = False,
                    existing: TitleDoc | None = None) -> TitleDoc | None:
        """Write the draft's layers (meta + provenance + chapters), preserving the
        user layer untouched — a commit can never roll back a star or read progress.
        `existing`: the document as the caller read it, under this same lock."""
        with self._lock(title_id):
            if existing is None:
                existing = self.load(title_id)
            if existing is None and not create:
                return None
            if existing is not None and existing.schema_version > CURRENT_SCHEMA:  # before the shelf moves
                raise NewerDocument(f"{title_id} was written by a newer longbox — this one only reads it")
            # the TYPE decides the shelf — a change moves the whole directory
            self._relocate_for_type(safe_id(title_id), draft.meta.type)
            doc = TitleDoc(meta=draft.meta, provenance=draft.provenance, chapters=draft.chapters)
            if existing is not None:
                doc.user = existing.user
                # A field the registry no longer offers is ABSENT from the draft,
                # not emptied by it: the editor builds itself from the registry,
                # so a definition that was deleted simply stops being asked for.
                # Without this, removing a field definition would quietly delete
                # every title's values the next time each was saved — and the
                # promise that re-adding it brings them back would be a lie.
                # A field that IS offered and left blank arrives as an empty
                # value, so clearing one still works exactly as before.
                for key, value in existing.meta.custom.items():
                    doc.meta.custom.setdefault(key, value)
            self._save(title_id, doc)
            return doc

    def patch_user(self, title_id: str, patch: UserPatch) -> TitleDoc | None:
        """Instant write-through of the user layer; the meta layers stay untouched."""
        with self._lock(title_id):
            doc = self.load(title_id)
            if doc is None:
                return None
            if patch.fav is not None:
                doc.user.fav = patch.fav
            if patch.rating is not None:
                doc.user.rating = max(0, min(5, patch.rating))
            if patch.read:
                doc.user.read.update(patch.read)
            if patch.position:
                # a resume point, not a rating: 0 means "start over", so it is
                # stored as sent rather than treated as "no value"
                doc.user.position.update({k: max(0.0, float(v)) for k, v in patch.position.items()})
            if patch.reader is not None:
                doc.user.reader = patch.reader.model_dump()
            # How the reader shows a title is not a change TO the title: the
            # library's "updated" order is this document's mtime, and a zoom
            # tweak must not lift the title to the top of the shelf. The stamp
            # still MOVES — past anything a share rounds away — because backups,
            # mirrors and other indexes find a changed file by it.
            path = self._doc_path(title_id)
            before = path.stat() if patch.model_fields_set == {"reader"} else None
            self._save(title_id, doc)
            if before is not None:
                try:
                    os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns + _STAMP_STEP_NS))
                except OSError:
                    pass  # the write landed; only the shelf order moves
            return doc

    def delete(self, title_id: str) -> bool:
        with self._lock(title_id):
            d = self._dir(title_id)
            if not d.is_dir():
                return False
            parent = d.parent
            self.let_go(title_id, None)
            shutil.rmtree(d)
            self._loc.pop(safe_id(title_id), None)
            try:
                if parent != self.root and not any(parent.iterdir()):
                    parent.rmdir()
            except OSError:
                pass
            return True

    # ---- chapter media (downloaded archives + provenance sidecars) ----
    # VAULT INVARIANT: `chapters/<chapter-id>.zip` is ALWAYS a plain zip — cbz
    # keeps its bytes under the .zip name, rar/7z are repacked at ingest, and
    # an unreadable archive is rejected rather than stored opaque. So every
    # page operation works on every stored chapter. `chapters/<chapter-id>.json`
    # records where the file came from (the download source is independent of
    # the title's metadata source — different chapters and languages may come
    # from different sites).

    def _chapters_dir(self, title_id: str) -> Path:
        return self._dir(title_id) / "chapters"

    def chapter_archive_target(self, title_id: str, chapter_id: str) -> Path:
        """Where a NEW chapter archive lives (zip) — for pages added by hand to
        a row that has no file yet. Ensures the directory exists."""
        d = self._chapters_dir(title_id)
        self.make_dir(d)
        return d / f"{safe_id(chapter_id)}.zip"

    def chapters_dir(self, title_id: str) -> Path:
        """Where the title's chapter media lives (may not exist yet)."""
        return self._chapters_dir(title_id)

    def incoming_path(self, title_id: str, suffix: str) -> Path:
        """A scratch name for media on its way into this title: on the vault's
        own volume, so the ingest that follows is a rename rather than a second
        copy, and named `.tmp`, so whatever an interruption leaves behind is
        what the stray sweep collects."""
        d = self._chapters_dir(title_id)
        self.make_dir(d)
        return media.tmp_path(d / f"incoming{suffix}")

    def chapters_stamp(self, title_id: str) -> int:
        """When the title's chapter directory last changed. Chapter media is not
        part of `title.json`, so this is the second half of "has anything about
        this title changed since the index saw it"."""
        try:
            return (self._dir_fast(title_id) / "chapters").stat().st_mtime_ns
        except OSError:
            return 0

    def chapter_files(self, title_id: str) -> dict[str, Path]:
        """Every chapter's stored media, from ONE directory listing.

        `chapter_media_path` answers for a single chapter and pays up to ten
        filesystem round trips to do it (the zip, then each video extension,
        then a glob) — which is right when someone opens one chapter and ruinous
        when something walks the whole library: on a network vault that is the
        difference between seconds and minutes. Anything iterating chapters
        reads the directory once through this instead.

        Precedence matches `chapter_media_path` exactly: `.zip` wins, then a
        video container, then whatever else is there."""
        out: dict[str, Path] = {}
        d = self._chapters_dir(title_id)
        try:
            # a listing's entries carry their stat data: no round trip per file
            with os.scandir(d) as items:
                entries = [Path(e.path) for e in items if e.is_file()]
        except FileNotFoundError:  # nothing stored; any other failure is no answer
            return out
        for p in sorted(entries):
            name, suffix = p.name, p.suffix.lower()
            if suffix == ".json" or name.endswith(".tmp"):
                continue
            if derived_owner(name):
                continue
            stem = p.stem
            rank = 0 if suffix == ".zip" else (1 if suffix in media.VIDEO_EXTS else 2)
            best = out.get(stem)
            if best is None:
                out[stem] = p
                continue
            best_rank = 0 if best.suffix.lower() == ".zip" else (
                1 if best.suffix.lower() in media.VIDEO_EXTS else 2)
            if rank < best_rank:
                out[stem] = p
        return out

    def chapter_media_path(self, title_id: str, chapter_id: str) -> Path | None:
        """The chapter's stored file. `.zip` WINS for page media: a leftover from
        an interrupted conversion (the pre-conversion `.7z`, a half-written
        `.tmp`) must never be served in place of the real thing. A video chapter
        has no zip — its own container IS the file."""
        stem = safe_id(chapter_id)
        d = self._chapters_dir(title_id)
        if not d.is_dir():
            return None
        canonical = d / f"{stem}.zip"
        if canonical.is_file():
            return canonical
        for ext in sorted(media.VIDEO_EXTS):
            video = d / f"{stem}{ext}"
            if video.is_file():
                return video
        for p in sorted(d.glob(f"{stem}.*")):
            if (p.is_file() and p.suffix != ".json" and not p.name.endswith(".tmp")
                    and not derived_owner(p.name)):
                return p
        return None

    def chapter_copy_path(self, title_id: str, chapter_id: str) -> Path:
        return self._chapters_dir(title_id) / f"{safe_id(chapter_id)}{COPY_SUFFIX}"

    def chapter_frames_path(self, title_id: str, chapter_id: str, kind: str) -> Path:
        """Where an episode's stored stills live: beside their media, in the vault.

        Two kinds, cut in the same pass — `poster` is the single frame a tile
        wears, `sheet` the contact grid a title page shows until playback is
        asked for. Beside the media, not in a cache directory: the vault is the
        source of truth, and a frame the app decoded once should survive a
        rebuilt index, a moved library and a machine change, instead of being
        re-pulled from the video."""
        return self._chapters_dir(title_id) / f"{safe_id(chapter_id)}.{kind}.jpg"

    def write_chapter_frames(self, title_id: str, chapter_id: str, kind: str,
                             data: bytes) -> None:
        with self._lock(title_id):
            self.make_dir(self._chapters_dir(title_id))
            _atomic_write(self.chapter_frames_path(title_id, chapter_id, kind), data)

    # an episode's subtitles live beside it (library/subtitles.py)
    def subtitle_path(self, title_id: str, chapter_id: str, n: int) -> Path:
        return self._chapters_dir(title_id) / subtitles.vtt_name(safe_id(chapter_id), n)

    def write_subtitle(self, title_id: str, chapter_id: str, n: int, vtt: bytes,
                       original: bytes, ext: str) -> None:
        with self._lock(title_id):
            d = self._chapters_dir(title_id)
            self.make_dir(d)
            stem = safe_id(chapter_id)
            _atomic_write(d / subtitles.orig_name(stem, n, ext), original)
            _atomic_write(d / subtitles.vtt_name(stem, n), vtt)

    def delete_subtitle(self, title_id: str, chapter_id: str, n: int) -> None:
        with self._lock(title_id):
            stem = safe_id(chapter_id)
            for p in self._chapters_dir(title_id).glob(f"{stem}.sub-{n}.*"):
                if subtitles.owner_stem(p.name) == stem:
                    _unlink_stubborn(p)

    def chapter_sidecars(self, title_id: str) -> dict[str, dict]:
        """All chapter sidecars, keyed by the chapter file stem (safe id)."""
        d = self._chapters_dir(title_id)
        out: dict[str, dict] = {}
        if not d.is_dir():
            return out
        for p in d.glob("*.json"):
            try:
                out[p.stem] = json.loads(p.read_text(encoding="utf-8"))
            except (ValueError, OSError):
                continue
        return out

    def chapter_sidecar(self, title_id: str, chapter_id: str) -> dict | None:
        """ONE chapter's sidecar. `chapter_sidecars` globs the directory and
        parses every file in it, which is right for a caller that wants them all
        and a title-sized waste for a caller that wants one."""
        p = self._chapters_dir(title_id) / f"{safe_id(chapter_id)}.json"
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            return None

    def write_chapter_sidecar(self, title_id: str, chapter_id: str, sidecar: dict) -> None:
        with self._lock(title_id):
            d = self._chapters_dir(title_id)
            self.make_dir(d)
            _atomic_write(d / f"{safe_id(chapter_id)}.json",
                          json.dumps(sidecar, indent=2, ensure_ascii=False).encode("utf-8"))

    def ingest_chapter_media(self, title_id: str, chapter_id: str, src: Path, sidecar: dict,
                             *, filename: str = "", digest: bool = True, remux: bool = True,
                             told: dict | None = None) -> Path:
        """Move a downloaded/imported file into the vault and write its sidecar.

        PAGE media becomes `<stem>.zip`: zip content (incl. cbz) moves as-is,
        rar/7z are repacked, and an unreadable archive raises
        UnsupportedArchiveError BEFORE anything in the vault is touched. VIDEO
        media is stored as the file itself under the extension its bytes give
        it (`media.video_ext_of`) — an episode gains nothing from a zip and
        would pay a full rewrite for every edit; one that is no video raises.
        The sidecar always describes the file actually stored. `digest`: off
        for a file that arrived without being read (a hard link) — Health
        stamps it later; `remux` off leaves an mp4's index to the
        background (library/faststart.py), and `told` gets `later`.
        """
        arrived_as = Path(filename or src.name).name
        named = Path(arrived_as).suffix.lower()
        video_ext = media.video_ext_of(src, named)  # the bytes decide, whatever the name says
        as_video = named in media.VIDEO_EXTS or video_ext is not None
        if as_video and video_ext is None:
            raise media.UnsupportedArchiveError(f"not a video — the file is {media.what_is(src)}")
        with self._lock(title_id):
            self.let_go(title_id, chapter_id)
            d = self._chapters_dir(title_id)
            self.make_dir(d)
            stem = safe_id(chapter_id)
            final = d / (f"{stem}{video_ext}" if as_video else f"{stem}.zip")
            tmp = media.tmp_path(final)
            if as_video:
                shutil.move(str(src), tmp)
            elif zipfile.is_zipfile(src):
                shutil.move(str(src), tmp)  # may cross filesystems (temp → vault)
            else:
                media.repack_to_zip(src, tmp)  # raises before the vault changes
                src.unlink(missing_ok=True)
            # the new archive lands FIRST; only then do the old ones go. The
            # reverse order leaves the chapter with no media at all if anything
            # fails in between.
            media.replace_atomically(tmp, final)
            # The new media is already in place, so the leftovers of a former
            # extension (.webm replaced by .mp4) MUST go: `chapter_media_path`
            # globs, and a stale sibling would be served instead of what was
            # just downloaded. One that is still held open is renamed out of the
            # glob's way — Windows refuses to unlink an open file but renames it
            # happily, and `.tmp` is what the stray sweep collects.
            for old in d.glob(f"{stem}.*"):
                if old == final or old.suffix == ".json":
                    continue
                if as_video and subtitles.owner_stem(old.name) == stem:
                    continue  # the episode's subtitles outlive the file they were made for
                try:
                    _unlink_stubborn(old, tries=2)
                except media.MediaInUseError:
                    old.rename(media.tmp_path(old))
            # a re-ingest over an existing chapter continues its revision, so a
            # browser holding the previous pages cannot match the new URLs
            prev = self.chapter_sidecars(title_id).get(stem, {})
            # what the app can actually open, decided ONCE at ingest — a list
            # must not have to guess, and the human must not find out by clicking
            facts = media.probe_video(final) if as_video else {}
            # Do it now, while the file is arriving anyway: an index behind the
            # media costs a fetch of the file's tail before the first frame, and
            # every far seek pays again. A refusal is not a failure — the
            # episode is stored either way, and the sidecar records which it is.
            later = as_video and video_ext in media.FASTSTART_EXTS and not facts["faststart"]
            sha = media.remux_faststart(final) if later and remux else ""
            facts = media.probe_video(final) if sha else facts
            later = later and not remux
            if later and told is not None:
                told["later"] = True
            sha = sha or (media.digest_of(final) if digest else "")
            content = sha if as_video else media.content_digest(final)
            sidecar = {**sidecar,
                       # The vault renames every file to the chapter's id, so
                       # this is the only record of what the episode or chapter
                       # was actually called where it came from.
                       "origName": arrived_as,
                       "kind": "video" if as_video else "pages",
                       **facts,
                       **({faststart.LATER: True} if later else {}),
                       **({"subtitles": prev["subtitles"]} if as_video and prev.get("subtitles") else {}),
                       "pages": 0 if as_video else len(media.image_entries(final)),
                       "size": final.stat().st_size,
                       # taken HERE, while the file is still warm from being
                       # written — the same read after the fact costs a full
                       # pass over a network vault; a file linked in was never
                       # read, and is left to Health
                       **({"sha256": sha} if sha else {}),
                       # what the chapter SHOWS, for finding the same content
                       # stored twice — see media.content_digest; an episode's
                       # is its file's
                       **({"content": content} if content else {}),
                       "rev": int(prev.get("rev") or 0) + 1}
            _atomic_write(d / f"{stem}.json",
                          json.dumps(sidecar, indent=2, ensure_ascii=False).encode("utf-8"))
            return final

    # ---- the one-time archive-normalization marker ----
    # Ingest enforces the zip invariant for everything NEW, so the sweep is a
    # migration for content that predates it (or was dropped into the vault by
    # hand). It runs once per vault; Settings can re-run it on demand.

    def _vault_meta(self) -> dict:
        try:
            return json.loads((self.root / VAULT_FILE).read_text(encoding="utf-8"))
        except (ValueError, OSError):
            return {}

    def _meta_to_change(self) -> dict:
        """vault.json is the vault's identity as well as its markers, so it is
        changed only on top of what it SAYS: a read that failed (a share that
        blinked) raises instead of answering "nothing" and having the write that
        follows drop the id. A file that does not parse holds nothing worth
        keeping — markers that make a pass run once more, an id the next open
        replaces."""
        try:
            meta = json.loads((self.root / VAULT_FILE).read_text(encoding="utf-8"))
        except (FileNotFoundError, ValueError):
            return {}
        return meta if isinstance(meta, dict) else {}

    def _write_vault_meta(self, meta: dict) -> None:
        _atomic_write(self.root / VAULT_FILE, json.dumps(meta, indent=2, ensure_ascii=False).encode("utf-8"))

    def _identity(self) -> str:
        with _doc_lock(self.root / VAULT_FILE):
            meta = self._meta_to_change()
            if not (isinstance(meta.get("id"), str) and meta["id"]):
                meta["id"] = uuid.uuid4().hex  # a vault from before vaults had one
                self._write_vault_meta(meta)
            return meta["id"]

    def _update_vault_meta(self, **changes: object) -> None:
        with _doc_lock(self.root / VAULT_FILE):
            meta = self._meta_to_change()
            meta.update(changes)
            self._write_vault_meta(meta)

    def still_here(self) -> bool:
        """Whether the folder at the vault's path is still this vault. Asked by
        the watchdog off the request path: on a drive that dropped this read can
        take the network's whole timeout."""
        try:
            meta = json.loads((self.root / VAULT_FILE).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return False
        return isinstance(meta, dict) and meta.get("id") == self.id

    def make_dir(self, path: Path) -> Path:
        """Every folder the vault makes is made here, and only under a root that
        still holds its vault.json. A share that dropped leaves its mount point
        behind as an empty local folder, and a drive letter can come back as
        another share: making the folders a write needs would quietly build a
        second, local library there. One stat, paid only when a folder is new."""
        if not path.is_dir():
            if not (self.root / VAULT_FILE).is_file():
                raise VaultGone(f"{self.root} is no longer the vault — nothing is written there")
            path.mkdir(parents=True, exist_ok=True)
        return path

    def needs_normalize(self) -> bool:
        return int(self._vault_meta().get("zipNormalized", 0)) < NORMALIZE_VERSION

    def mark_normalized(self) -> None:
        self._update_vault_meta(zipNormalized=NORMALIZE_VERSION)

    def needs_faststart(self) -> bool:
        return int(self._vault_meta().get("videoFaststart", 0)) < FASTSTART_VERSION

    def mark_faststart(self) -> None:
        self._update_vault_meta(videoFaststart=FASTSTART_VERSION)

    def needs_previews(self) -> bool:
        return int(self._vault_meta().get("tilePreviews", 0)) < PREVIEWS_VERSION

    def mark_previews(self) -> None:
        self._update_vault_meta(tilePreviews=PREVIEWS_VERSION)

    # ---- what has been done to this vault -----------------------------------
    #
    # A log of the operations run against THIS library, so it travels with the
    # library and switching between two of them switches their histories too.
    #
    # Its own file, NOT `vault.json`: that one is read on every startup for the
    # migration markers, and the last report is large enough that parsing it
    # there would make the app pay for it on every launch.

    HISTORY_KEEP = 20

    def _health_path(self) -> Path:
        return self.root / "health.json"

    def health(self) -> dict:
        p = self._health_path()
        if not p.is_file():
            return {"history": [], "lastCheck": None}
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            return {"history": [], "lastCheck": None}
        return {"history": data.get("history") or [], "lastCheck": data.get("lastCheck")}

    def write_health(self, *, entry: dict | None = None, last_check: dict | None = None) -> None:
        """Append one operation to the log, and optionally replace the stored
        report. Only the newest few are kept — this is a record of what happened
        lately, not an audit trail."""
        with self._lock("__health__"):
            cur = self.health()
            history = cur["history"]
            if entry is not None:
                history = [entry, *history][: self.HISTORY_KEEP]
            payload = {"schema": 1, "history": history,
                       "lastCheck": cur["lastCheck"] if last_check is None else last_check}
            _atomic_write(self._health_path(),
                          json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8"))

    def refresh_stored_episodes(self, episodes: dict[str, dict[str, dict]] | None = None, *,
                                stop=None) -> tuple[int, list[str]]:
        """Bring stored episodes up to what the app now records: the index moved
        in front of the media where that applies, plus the two facts a listing
        must never guess — which container it is, and whether the app can play
        it. Ingest does all of this for anything arriving now; this is the
        one-time pass for what was already in the vault.

        `episodes` is what the caller's index already holds — title id ->
        {stem: sidecar} for every episode — and only the files whose sidecar
        could be out of date are opened: on a network vault, walking every
        title's chapters to find a handful of videos is the whole cost of the
        pass. None (an index not filled yet) walks the vault instead.

        Returns how many EPISODES changed and which TITLES they belong to — the
        caller has to refresh exactly those index rows, and must not have to
        rediscover them by comparing timestamps."""
        changed = 0
        touched: list[str] = []
        for sid, p in self._episode_files(episodes):
            if stop is not None and stop.is_set():
                break  # the library is closing — the rest waits for next time
            with self._lock(sid):
                if not p.is_file():
                    continue
                stamp = media.probe_video(p)
                rewrote = ""
                if p.suffix.lower() in media.FASTSTART_EXTS and not stamp["faststart"]:
                    rewrote = media.remux_faststart(p)
                    if rewrote:  # new bytes, so a new digest — taken as they were written
                        stamp = {**media.probe_video(p), "sha256": rewrote, "content": rewrote}
                if self._restamp_episode(p.parent, p.stem, stamp, bump=bool(rewrote)):
                    changed += 1
                    if sid not in touched:
                        touched.append(sid)
        return changed, touched

    def _episode_files(self, episodes: dict[str, dict[str, dict]] | None):
        if episodes is None:
            for sid in self.list_ids():
                home = self._find(sid)
                d = home / "chapters" if home is not None else None
                if d is None or not d.is_dir():
                    continue
                for p in list(d.glob("*")):
                    if p.suffix.lower() in media.VIDEO_EXTS and not derived_owner(p.name) and p.is_file():
                        yield sid, p
            return
        for sid, sides in episodes.items():
            for stem, side in sides.items():
                if not faststart.stale(side):
                    continue
                ext = side.get("container")
                p = self._chapters_dir(sid) / f"{stem}.{ext}" if ext else self.chapter_media_path(sid, stem)
                if p is not None:
                    yield sid, p

    def _restamp_episode(self, chapters: Path, stem: str, stamp: dict, *, bump: bool) -> bool:
        """The revision moves ONLY when the bytes did. A remux rearranges them
        without changing their number, so the media version would otherwise
        REPEAT — and a repeated version is what serves a stale range back.
        Describing the same bytes better must invalidate nothing."""
        side_path = chapters / f"{stem}.json"
        side: dict = {}
        if side_path.is_file():
            try:
                side = json.loads(side_path.read_text(encoding="utf-8"))
            except (ValueError, OSError):
                side = {}
        merged = {**side, **stamp}
        merged.pop(faststart.LATER, None)  # tried: whether it moved or not, it is done
        if bump:
            merged["rev"] = int(side.get("rev") or 0) + 1
        if merged == side:
            return False
        _atomic_write(side_path, json.dumps(merged, indent=2, ensure_ascii=False).encode("utf-8"))
        return True

    def normalize_chapter_archives(self, *, force: bool = False, stop=None,
                                   progress=None,
                                   ids: list[str] | None = None) -> tuple[int, list[str]]:
        """Consistency pass over the whole vault (part of the zip invariant):
        cbz files are renamed to .zip, rar/7z get repacked when a reader is
        available. A file nothing can read is left alone AND remembered in the
        sidecar (`convertFailed` = its mtime) so a later pass doesn't burn time
        on the same hopeless conversion; `force` retries those too (the point of
        the manual re-run — e.g. after installing unrar).

        Returns how many ARCHIVES changed and which TITLES they belong to — the
        caller has to refresh exactly those index rows, and must not have to
        rediscover them by comparing timestamps."""
        changed = 0
        touched: list[str] = []
        # The caller normally hands these in from the index, which already knows
        # every title — including ones dropped into the folder by hand, because
        # opening the library scans for them. Listing the shelves again here is
        # two more round trips per title before the pass can report or be
        # stopped. `list_ids()` stays for the startup migration, which may run
        # before the index has been filled.
        ids = self.list_ids() if ids is None else ids
        if progress is not None:
            progress(0, len(ids))
        for done, sid in enumerate(ids, 1):
            if stop is not None and stop.is_set():
                break  # the library is closing — leave the rest for next time
            if progress is not None:
                progress(done, len(ids))
            home = self._find(sid)
            d = home / "chapters" if home is not None else None
            if d is None or not d.is_dir():
                continue
            known = {q.stem for q in d.glob("*.json")}
            for p in list(d.glob("*")):
                if not p.is_file() or p.suffix == ".json" or p.name.endswith(".tmp"):
                    continue
                # An episode is stored as the file it arrived as, and a still is
                # a still: neither can ever become a page archive, and trying
                # was a failed repack per video per run — the manual button
                # passes `force`, so not even the remembered failure stopped it.
                if p.suffix.lower() in media.VIDEO_EXTS:
                    continue
                if derived_owner(p.name):
                    continue
                # A `.zip` the vault has a sidecar for came through ingest, which
                # enforces the invariant on the way in. Opening it to confirm is
                # a read of every archive in the library, every time this runs;
                # whether its bytes are still good is the health check's job.
                if p.suffix == ".zip" and p.stem in known:
                    continue
                if p.suffix == ".zip" and zipfile.is_zipfile(p):
                    continue
                with self._lock(sid):
                    final = p.with_suffix(".zip")
                    # A stray `ch-5.cbz` next to a stored `ch-5.zip` is NOT this
                    # chapter's archive — converting it would replace 40 captured
                    # pages with whatever was dropped in. The stored zip wins,
                    # exactly as chapter_media_path resolves it; the stray file
                    # stays where it is.
                    if final != p and final.is_file() and zipfile.is_zipfile(final):
                        continue
                    side_path = d / f"{final.stem}.json"
                    side: dict = {}
                    if side_path.is_file():
                        try:
                            side = json.loads(side_path.read_text(encoding="utf-8"))
                        except (ValueError, OSError):
                            side = {}
                    try:
                        mark = f"{p.stat().st_mtime_ns:x}"
                    except OSError:
                        continue
                    if not force and side.get("convertFailed") == mark:
                        continue  # this exact file already failed — don't retry it
                    try:
                        if zipfile.is_zipfile(p):  # a cbz — same container, new name
                            if final != p:
                                os.replace(p, final)
                        else:
                            media.repack_to_zip(p, final)
                            if final != p:
                                p.unlink(missing_ok=True)
                    except (media.UnsupportedArchiveError, OSError, RuntimeError):
                        # remember the failure ONLY where a sidecar already
                        # exists: creating one would make an unreadable file
                        # look like a downloaded chapter to the whole UI
                        if side_path.is_file():
                            side["convertFailed"] = mark
                            _atomic_write(side_path,
                                          json.dumps(side, indent=2, ensure_ascii=False).encode("utf-8"))
                            # a sidecar the index carries changed, so this title
                            # needs re-reading even though nothing converted
                            if sid not in touched:
                                touched.append(sid)
                        continue
                    side.pop("convertFailed", None)
                    side["pages"] = len(media.image_entries(final))
                    side["size"] = final.stat().st_size
                    side["sha256"] = media.digest_of(final)
                    side["content"] = media.content_digest(final)
                    # a converted archive is a new file: everything cached for
                    # the old one has to miss, exactly as after a page edit
                    side["rev"] = int(side.get("rev") or 0) + 1
                    _atomic_write(side_path,
                                  json.dumps(side, indent=2, ensure_ascii=False).encode("utf-8"))
                    changed += 1
                    if sid not in touched:
                        touched.append(sid)
        return changed, touched

    def delete_chapter_media(self, title_id: str, chapter_id: str) -> bool:
        """Delete a chapter's files. Raises MediaInUseError when Windows will not
        let go of one — a video the player still holds open, most often the very
        episode the human is watching while pressing delete."""
        with self._lock(title_id):
            stem = safe_id(chapter_id)
            d = self._chapters_dir(title_id)
            if not d.is_dir():
                return False
            self.let_go(title_id, chapter_id)
            files = sorted(d.glob(f"{stem}.*"))
            if not files:
                return False
            # ORDER MATTERS. The media is the file something may still hold, so
            # it goes first and takes the whole delete down with it if it will
            # not go — leaving the chapter exactly as it was. Deleting the
            # sidecar first (glob order) left entries that had lost every fact
            # about themselves while their video was still sitting there.
            media_path = self.chapter_media_path(title_id, chapter_id)
            if media_path is not None:
                _unlink_stubborn(media_path)
            for p in files:
                if p != media_path:
                    _unlink_stubborn(p)
            return True

    # ---- the authors user layer (favorites) ----
    # Authors are DERIVED from titles and have no directory of their own; the
    # user's favorite marks live in one small vault-level file (write-through,
    # atomic, keyed by the author's stable id).

    def _authors_path(self) -> Path:
        return self.root / "authors.json"

    def author_favorites(self) -> set[str]:
        p = self._authors_path()
        if not p.is_file():
            return set()
        try:
            return set(json.loads(p.read_text(encoding="utf-8")).get("favorites", []))
        except (ValueError, OSError):
            return set()

    def set_author_favorite(self, author_id: str, value: bool) -> set[str]:
        with self._authors_lock:  # read-modify-write: two toggles must not race
            favs = self.author_favorites()
            if value:
                favs.add(author_id)
            else:
                favs.discard(author_id)
            _atomic_write(self._authors_path(), json.dumps({"favorites": sorted(favs)}, indent=2).encode("utf-8"))
            return favs

    # ---- covers ----

    def _cover_names(self, title_id: str) -> dict[int, str]:
        """Slot → file name — ONE directory listing, never a stat per slot per
        extension."""
        try:
            with os.scandir(self._dir(title_id)) as items:
                return _cover_slots(it.name for it in items if it.is_file())
        except FileNotFoundError:  # no folder yet; any other failure is no answer
            return {}

    def cover_paths(self, title_id: str) -> list[Path]:
        """Every stored cover, in display order."""
        d = self._dir(title_id)
        names = self._cover_names(title_id)
        return [d / names[slot] for slot in sorted(names)]

    def cover_path(self, title_id: str, slot: int = 0) -> Path | None:
        """One stored cover by DISPLAY position (not by file name): after a
        delete compacts the slots, position and name agree again anyway."""
        paths = self.cover_paths(title_id)
        return paths[slot] if 0 <= slot < len(paths) else None

    def write_cover(self, title_id: str, data: bytes, ext: str, slot: int = 0) -> Path:
        """Store cover bytes in one slot, replacing whatever that slot held."""
        with self._lock(title_id):
            d = self._dir(title_id)
            self.make_dir(d)
            before = None
            for old in _COVER_EXTS:
                p = d / _cover_name(slot, old)
                try:
                    st = p.stat()
                    before = (st.st_mtime_ns, st.st_size)
                except OSError:
                    pass
                p.unlink(missing_ok=True)
            path = d / _cover_name(slot, ext)
            _atomic_write(path, data)
            # The cover is cached under (mtime, size). A replacement of the same
            # size landing inside one filesystem tick would reuse that key — and
            # a network share can round timestamps to whole seconds. Make the
            # stamp differ by construction rather than hope it does.
            st = path.stat()
            if before == (st.st_mtime_ns, st.st_size):
                bump = st.st_mtime_ns + 10_000_000  # 10ms: past any rounding
                os.utime(path, ns=(bump, bump))
            return path

    def add_cover(self, title_id: str, data: bytes, ext: str) -> Path | None:
        """Store one MORE cover, in the first slot nothing occupies. None when
        the title already fills them all — a silent no-op would read as a button
        that does nothing.

        The first FREE slot, not the count: an interrupted reorder, or files
        dropped into the vault by hand, can leave a gap, and "how many are
        there" would then name a slot that already holds a cover — which this
        write would delete."""
        with self._lock(title_id):
            used = self._cover_names(title_id)
            free = next((n for n in range(MAX_COVERS) if n not in used), None)
            if free is None:
                return None
            return self.write_cover(title_id, data, ext, slot=free)

    def delete_cover(self, title_id: str, slot: int | None = None) -> None:
        """Remove one cover (by display position) or, with no slot, all of them.
        The survivors are renamed down so the slots stay a dense 0..n-1 — a hole
        would make "the third cover" mean two different files."""
        with self._lock(title_id):
            paths = self.cover_paths(title_id)
            if slot is None:
                for p in paths:
                    p.unlink(missing_ok=True)
                return
            if not 0 <= slot < len(paths):
                return
            keep = paths[:slot] + paths[slot + 1:]
            # compact FIRST, so an interrupted delete leaves a dense list rather
            # than a gap the next add would write into
            self._rename_slots(title_id, keep)
            if paths[slot].name not in {p.name for p in self.cover_paths(title_id)}:
                paths[slot].unlink(missing_ok=True)

    def set_cover_order(self, title_id: str, order: list[int]) -> None:
        """Re-slot the covers into `order` (display positions of the current
        list). Positions the caller left out keep their relative order at the
        end, so a stale list can reorder but never delete."""
        with self._lock(title_id):
            paths = self.cover_paths(title_id)
            seen: list[int] = []
            for i in order:
                if 0 <= i < len(paths) and i not in seen:
                    seen.append(i)
            seen.extend(i for i in range(len(paths)) if i not in seen)
            self._rename_slots(title_id, [paths[i] for i in seen])

    def _rename_slots(self, title_id: str, paths: list[Path]) -> None:
        """Lay `paths` out as slots 0..n-1.

        COPY, then replace, then remove what is left over — never rename the
        originals out of the way first. The target of one move is the source of
        another whenever the order really changes, and a crash between the two
        renames would leave the vault holding no bytes for that cover at all.
        This way every cover exists under some name at every instant; the worst
        an interruption leaves is a duplicate and a `.tmp` the stray sweep
        collects."""
        d = self._dir(title_id)
        staged: list[tuple[Path, str]] = []
        for i, src in enumerate(paths):
            tmp = media.tmp_path(d / f"cover-stage-{i}{src.suffix}")
            try:
                shutil.copyfile(src, tmp)
            except OSError:
                tmp.unlink(missing_ok=True)
                return  # a partial reorder is worse than none: leave the order alone
            staged.append((tmp, _cover_name(i, src.suffix.lstrip(".").lower())))
        for tmp, name in staged:
            try:
                media.replace_atomically(tmp, d / name)
            finally:
                tmp.unlink(missing_ok=True)
        keep = {name for _tmp, name in staged}
        for old in paths:
            if old.name not in keep:
                old.unlink(missing_ok=True)
