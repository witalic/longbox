"""Chapter media helpers. VAULT INVARIANT: every stored chapter archive is a
plain zip — whatever the site served (cbz IS zip; rar/7z get repacked on the
way in), so every page operation works on every stored chapter. A sidecar
keeps the download provenance. Pages are the archive's image entries in
natural order; page edits rewrite the archive atomically.
"""
from __future__ import annotations

import hashlib
import math
import os
import time
import re
import shutil
import threading
import uuid
import zipfile
from collections.abc import Iterable, Iterator
from contextlib import closing
from io import BytesIO
from itertools import chain
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from PIL.Image import Image as Picture

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif", ".bmp"}

# The SECOND kind of chapter media. A page chapter is a zip of images; a video
# chapter is the file itself — putting a 2 GB episode inside a zip would buy
# nothing and cost a full rewrite on every edit. The zip invariant is a rule
# about PAGE media, and this set is where the two kinds part company.
VIDEO_EXTS = {".mp4", ".m4v", ".webm", ".mkv", ".mov", ".avi", ".ts"}
# where an index can be moved to the front: the mp4 box layout
FASTSTART_EXTS = {".mp4", ".m4v"}
# WebM is a profile of Matroska; the window opens both, so what decides an
# mkv is the tracks it holds, not its name (see probe_video)
MATROSKA_EXTS = {".webm", ".mkv"}
VIDEO_CT_BY_EXT = {
    ".mp4": "video/mp4", ".m4v": "video/mp4", ".webm": "video/webm",
    ".mkv": "video/x-matroska", ".mov": "video/quicktime",
    ".avi": "video/x-msvideo", ".ts": "video/mp2t",
}


def is_video(name: str | Path) -> bool:
    return Path(name).suffix.lower() in VIDEO_EXTS


# fourcc -> what a browser calls it. Anything absent here is stored and listed
# like any other episode; the app simply does not claim it can play it.
_VIDEO_CODECS = {b"avc1": "h264", b"avc3": "h264", b"hvc1": "hevc", b"hev1": "hevc",
                 b"av01": "av1", b"vp09": "vp9", b"vp08": "vp8"}


def probe_mp4(path: Path) -> dict:
    """What an mp4 says about itself, without decoding it.

    Two things decide whether playback FEELS instant, and neither is visible
    from the file name:

    * where `moov` sits. A player cannot start until it has that index, so a
      file with `moov` behind the media makes the browser fetch the tail of a
      600 MB file before the first frame ("slow loading" that is not the
      network's fault).
    * the video codec. HEVC plays only where the platform decodes it in
      hardware; everywhere else the browser stutters or refuses.
    """
    out: dict = {"faststart": False, "codec": ""}
    try:
        size = path.stat().st_size
        with path.open("rb") as fh:
            offset, moov = 0, None
            while offset < size:
                fh.seek(offset)
                header = fh.read(8)
                if len(header) < 8:
                    break
                box = int.from_bytes(header[:4], "big")
                name = header[4:8]
                if box == 1:  # 64-bit size follows the header
                    box = int.from_bytes(fh.read(8), "big")
                if box <= 0:
                    break
                if name == b"moov":
                    moov = (offset, min(box, 32 * 1024 * 1024))
                    out["faststart"] = out.get("_seen_mdat") is not True
                    break
                if name == b"mdat":
                    out["_seen_mdat"] = True
                offset += box
            if moov is not None:
                fh.seek(moov[0])
                blob = fh.read(moov[1])
                for code, label in _VIDEO_CODECS.items():
                    if code in blob:
                        out["codec"] = label
                        break
                if out["codec"] in _PROFILES:
                    at = blob.find(b"avcC" if out["codec"] == "h264" else b"hvcC")
                    out["profile"] = _profile(out["codec"], blob[at + 4:at + 6]) if at >= 0 else ""
    except OSError:
        return {"faststart": False, "codec": ""}
    out.pop("_seen_mdat", None)
    return out


# The profile a decoder configuration record (avcC, hvcC) names — what a decoder
# has to handle. Chromium decodes HEVC only through the platform, and only Main
# and Main10 everywhere: Range Extensions (4:4:4, 4:2:2, 12-bit) reach it on some
# graphics only, and on the rest the picture is dropped while the sound plays
# over black. Its H.264 decoder stops at 8-bit 4:2:0, so High 10 — the usual
# anime encode — fails the same way.
_PROFILES = {
    "h264": {66: "baseline", 77: "main", 88: "extended", 100: "high",
             110: "high10", 122: "high422", 244: "high444"},
    "hevc": {1: "main", 2: "main10", 3: "main-still", 4: "rext"},
}
_UNDECODED_PROFILES = frozenset({"high10", "high422", "high444", "rext", "other"})


def _profile(codec: str, config: bytes) -> str:
    if len(config) < 2:
        return ""
    n = config[1] & 0x1F if codec == "hevc" else config[1]
    return _PROFILES[codec].get(n, "other")


# Matroska element IDs on the way from the file's head to each track's codec.
_EBML_HEADER = 0x1A45DFA3
_EBML_DOCTYPE = 0x4282
_MKV_SEGMENT = 0x18538067
_MKV_TRACKS = 0x1654AE6B
_MKV_CLUSTER = 0x1F43B675
_MKV_TRACK_ENTRY, _MKV_TRACK_TYPE, _MKV_CODEC_ID, _MKV_CODEC_PRIVATE = 0xAE, 0x83, 0x86, 0x63A2
_MAX_MKV_TRACKS = 4 * 1024 * 1024
# a track list sits a few elements into the segment; walking further means
# the file is not laid out the way anything plays it
_MAX_MKV_TOP_LEVEL = 64
# Matroska codec ID -> the name the rest of the app uses; any other ID is
# named by its first part ("A_AAC/MPEG4/LC" -> "aac", "A_EAC3" -> "eac3")
_MKV_CODECS = {"V_MPEG4/ISO/AVC": "h264", "V_MPEGH/ISO/HEVC": "hevc",
               "V_MPEG4/ISO/ASP": "mpeg4", "A_MPEG/L3": "mp3", "A_MPEG/L2": "mp2",
               "A_PCM/INT/LIT": "pcm", "A_PCM/INT/BIG": "pcm-be", "A_PCM/FLOAT/IEEE": "pcm-float"}
# What the window decodes out of an mkv. HEVC is out: Chromium takes it only
# where the platform decodes it. Audio decides as much as video does — a track
# the engine cannot decode is dropped without an error, and the episode would
# play in silence. Little-endian integer PCM, an MMD render's usual sound, plays
# in Electron 33 and 45; big-endian and float PCM play in both too (generated
# tracks), but no real file with them has been seen, so they are not let in.
_WEB_VIDEO_CODECS = frozenset({"h264", "vp8", "vp9", "av1"})
_WEB_AUDIO_CODECS = frozenset({"aac", "opus", "vorbis", "mp3", "flac", "pcm"})


def _ebml_vint(buf: bytes, at: int, *, marker: bool) -> tuple[int, int] | None:
    """The EBML variable-length integer at `at`, as (value, length). An element
    ID keeps its length marker, a size drops it."""
    if at >= len(buf) or not buf[at]:
        return None
    length = 9 - buf[at].bit_length()
    if at + length > len(buf):
        return None
    value = buf[at] if marker else buf[at] & (0xFF >> length)
    for b in buf[at + 1:at + length]:
        value = (value << 8) | b
    return value, length


def _ebml_element(buf: bytes, at: int) -> tuple[int, int, int | None] | None:
    """(id, header length, body size) of the element at `at`; the size is None
    when the file leaves it open (a live recording)."""
    eid = _ebml_vint(buf, at, marker=True)
    size = eid and _ebml_vint(buf, at + eid[1], marker=False)
    if not eid or not size:
        return None
    unknown = size[0] == (1 << (7 * size[1])) - 1
    return eid[0], eid[1] + size[1], None if unknown else size[0]


def _ebml_children(buf: bytes, start: int, end: int):
    at = start
    while at < end:
        el = _ebml_element(buf, at)
        if el is None or el[2] is None:
            return
        body = at + el[1]
        yield el[0], body, min(body + el[2], end)
        at = body + el[2]


def _mkv_codec_name(codec_id: str) -> str:
    return _MKV_CODECS.get(codec_id) or codec_id[2:].split("/")[0].lower()


def probe_matroska(path: Path) -> dict:
    """What a Matroska file (mkv, webm) holds, from its track list: the first
    video and the first audio track — the pair a browser plays — the picture's
    profile, and whether the list comes before the media (`faststart`). Nothing
    is decoded."""
    out: dict = {"codec": "", "audio": "", "faststart": True}
    try:
        with path.open("rb") as fh:
            def element_at(offset: int):
                fh.seek(offset)
                return _ebml_element(fh.read(12), 0)

            head = element_at(0)
            if head is None or head[0] != _EBML_HEADER or head[2] is None:
                return out
            seg_at = head[1] + head[2]
            seg = element_at(seg_at)
            if seg is None or seg[0] != _MKV_SEGMENT:
                return out
            at, tracks = seg_at + seg[1], None
            for _ in range(_MAX_MKV_TOP_LEVEL):
                el = element_at(at)
                if el is None or el[2] is None:
                    break
                if el[0] == _MKV_TRACKS:
                    tracks = (at + el[1], el[2])
                    break
                if el[0] == _MKV_CLUSTER:
                    out["faststart"] = False  # media before the list that describes it
                    break
                at += el[1] + el[2]
            if tracks is None or tracks[1] > _MAX_MKV_TRACKS:
                return out
            fh.seek(tracks[0])
            buf = fh.read(tracks[1])
    except OSError:
        return out
    for eid, start, end in _ebml_children(buf, 0, len(buf)):
        if eid != _MKV_TRACK_ENTRY:
            continue
        kind, codec, private = 0, "", b""
        for cid, cs, ce in _ebml_children(buf, start, end):
            if cid == _MKV_TRACK_TYPE:
                kind = int.from_bytes(buf[cs:ce], "big")
            elif cid == _MKV_CODEC_ID:
                codec = buf[cs:ce].rstrip(b"\0").decode("ascii", "replace")
            elif cid == _MKV_CODEC_PRIVATE:
                private = buf[cs:ce]
        key = {1: "codec", 2: "audio"}.get(kind)
        if key and codec and not out[key]:
            out[key] = _mkv_codec_name(codec)
            if key == "codec" and out[key] in _PROFILES:
                out["profile"] = _profile(out[key], private)
    return out


def probe_video(path: Path) -> dict:
    """What the vault records about an episode's bytes. Ingest, the one-time
    pass and first play all ask HERE, so none of them can describe the same
    file differently. `playable` is whether the window opens it as it stands:
    WebM always, an mp4 unless its picture's profile is one a browser does not
    decode, an mkv when the tracks it would play decode in a browser — mov, avi
    and ts never. What does not play gets a playable copy (library/copies.py)."""
    ext = path.suffix.lower()
    facts: dict = {"container": ext.lstrip("."), "playable": False, "codec": "", "faststart": True}
    if ext in FASTSTART_EXTS:
        held = probe_mp4(path)
        facts.update(held, playable=held.get("profile") not in _UNDECODED_PROFILES)
    elif ext in MATROSKA_EXTS:
        held = probe_matroska(path)
        facts.update(held, playable=ext == ".webm" or (
            held["codec"] in _WEB_VIDEO_CODECS and held.get("profile") not in _UNDECODED_PROFILES
            and (not held["audio"] or held["audio"] in _WEB_AUDIO_CODECS)))
    return facts


# Boxes on the path from `moov` down to the sample tables. Anything else is a
# leaf as far as this rewrite is concerned: descending into arbitrary payloads
# looking for four bytes that read like a box name is how a parser corrupts a
# file it did not understand.
_INDEX_CONTAINERS = frozenset({b"trak", b"mdia", b"minf", b"stbl"})
_MAX_MOOV = 64 * 1024 * 1024


def _top_level_boxes(fh, size: int) -> list[tuple[bytes, int, int]]:
    """(name, offset, total length) per top-level box, or [] if the file does
    not read as a clean sequence of them."""
    boxes: list[tuple[bytes, int, int]] = []
    offset = 0
    while offset < size:
        fh.seek(offset)
        header = fh.read(8)
        if len(header) < 8:
            break
        length = int.from_bytes(header[:4], "big")
        name = header[4:8]
        if length == 1:
            length = int.from_bytes(fh.read(8), "big")
        elif length == 0:
            length = size - offset  # "to the end of the file"
        if length < 8 or offset + length > size:
            return []
        boxes.append((name, offset, length))
        offset += length
    return boxes


def _shift_chunk_offsets(moov: bytearray, delta: int, media_box: tuple[int, int]) -> bool:
    """Add `delta` to every chunk offset in the index.

    False means the rewrite must be abandoned: an offset that does not land in
    the media box is one this code did not account for, and a 32-bit `stco`
    entry that no longer fits would silently point somewhere else."""
    lo, hi = media_box
    ok = True

    def walk(start: int, end: int) -> None:
        nonlocal ok
        pos = start
        while ok and pos + 8 <= end:
            length = int.from_bytes(moov[pos:pos + 4], "big")
            name = bytes(moov[pos + 4:pos + 8])
            head = 8
            if length == 1:
                length = int.from_bytes(moov[pos + 8:pos + 16], "big")
                head = 16
            if length < head or pos + length > end:
                ok = False
                return
            if name in _INDEX_CONTAINERS:
                walk(pos + head, pos + length)
            elif name in (b"stco", b"co64"):
                width = 4 if name == b"stco" else 8
                body = pos + head + 4  # version+flags, then the entry count
                count = int.from_bytes(moov[body:body + 4], "big")
                first = body + 4
                if first + count * width > pos + length:
                    ok = False
                    return
                for at in range(first, first + count * width, width):
                    old = int.from_bytes(moov[at:at + width], "big")
                    moved = old + delta
                    if not lo <= old < hi or moved >= 1 << (width * 8):
                        ok = False
                        return
                    moov[at:at + width] = moved.to_bytes(width, "big")
            pos += length

    walk(8, len(moov))  # the children of `moov`, past its own header
    return ok


def remux_faststart(path: Path) -> str:
    """Move an mp4's index in front of its media (`faststart_copy`), in place.
    Returns the sha256 of the file it wrote — "" when it did not rewrite, the
    file untouched."""
    try:
        made = faststart_copy(path)
        if made is None:
            return ""
        replace_atomically(made[0], path)
        return made[1]
    except OSError:
        return ""


def faststart_copy(path: Path, stop: threading.Event | None = None) -> tuple[Path, str] | None:
    """An mp4 rearranged with its index in front, written beside it, and the
    sha256 of that copy, taken as it was written; the caller puts it in place.

    A player cannot show a frame until it holds `moov`. Behind the media that
    costs a fetch of the file's tail before the first frame, and every far seek
    pays for it again. Moving it forward rearranges bytes — nothing is decoded
    or re-encoded, and the file keeps its exact length — but each chunk offset
    in the index is an ABSOLUTE file position, so all of them travel with the
    media. The copy needs the episode's size free beside it.

    None, writing nothing, for a file with nothing to move or one it cannot
    prove it understands: a fragmented file, more than one media box, an index
    that points outside it, or an offset that would no longer fit its field.
    A failed write raises, and so does `stop` (InterruptedError, noticed
    between chunks) — neither leaves a copy behind.
    """
    size = path.stat().st_size
    with path.open("rb") as fh:
        boxes = _top_level_boxes(fh, size)
        names = [name for name, _, _ in boxes]
        if not boxes or b"moof" in names:
            return None
        if names.count(b"moov") != 1 or names.count(b"mdat") != 1:
            return None
        moov_at, moov_len = next((o, ln) for n, o, ln in boxes if n == b"moov")
        mdat_at, mdat_len = next((o, ln) for n, o, ln in boxes if n == b"mdat")
        if moov_at < mdat_at or moov_len > _MAX_MOOV:
            return None  # already in front, or an index too big to hold

        fh.seek(moov_at)
        moov = bytearray(fh.read(moov_len))
        if len(moov) != moov_len:
            return None
        if not _shift_chunk_offsets(moov, moov_len, (mdat_at, mdat_at + mdat_len)):
            return None

        tmp = tmp_path(path)
        try:
            with tmp.open("wb") as raw:
                out = _Hashed(raw, stop)
                for name, offset, length in boxes:
                    if name == b"ftyp":
                        _copy_range(fh, out, offset, length)
                out.write(moov)
                for name, offset, length in boxes:
                    if name not in (b"ftyp", b"moov"):
                        _copy_range(fh, out, offset, length)
            # a rearrangement that changed the byte count, or left the index
            # where it was, is one to throw away rather than trust
            if tmp.stat().st_size != size or not probe_mp4(tmp).get("faststart"):
                tmp.unlink(missing_ok=True)
                return None
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
    return tmp, out.sha.hexdigest()


class _Hashed:
    """A file being written, hashed as it goes — and where a stop is noticed."""

    def __init__(self, out, stop: threading.Event | None) -> None:
        self.out, self.stop, self.sha = out, stop, hashlib.sha256()

    def write(self, data: bytes | bytearray) -> None:
        if self.stop is not None and self.stop.is_set():
            raise InterruptedError("stopped")
        self.out.write(data)
        self.sha.update(data)


def _copy_range(fh, out, offset: int, length: int) -> None:
    fh.seek(offset)
    left = length
    while left > 0:
        chunk = fh.read(min(4 * 1024 * 1024, left))
        if not chunk:
            raise OSError("short read while rearranging an episode")
        left -= len(chunk)
        out.write(chunk)


def video_ext_of(path: Path, ext: str = "") -> str | None:
    """The extension a video file is stored under: its own — `ext`, or the
    path's when the file sits under a scratch name — while its bytes agree,
    the one its bytes name when they do not, and None when they are no video.

    The same rule the zip invariant applies to page media: never store an
    opaque file. A site that answers a download with an HTML error page names
    it `.mp4` just as readily, and an episode that turns out to be 400 bytes of
    markup is refused at ingest, not discovered at play time. A Matroska file
    called `.mp4` is another matter — a good episode under a wrong name — and is
    kept under the name of what it is, since everything after ingest (the
    probes, the content type it is served with, a playable copy) reads the
    stored extension."""
    try:
        with path.open("rb") as fh:
            head = fh.read(512)
    except OSError:
        return None
    ext = (ext or path.suffix).lower()
    if head[4:8] == b"ftyp":
        return ext if ext in {".mp4", ".m4v", ".mov"} else ".mov" if head[8:12] == b"qt  " else ".mp4"
    if head[:4] == _EBML_HEADER.to_bytes(4, "big"):
        return ext if ext in MATROSKA_EXTS else ".webm" if _ebml_doctype(head) == "webm" else ".mkv"
    if head[:4] == b"RIFF" and head[8:12] == b"AVI ":
        return ".avi"
    # one sync byte is all a .ts has to show; under any other name it takes a
    # run of them, 188 bytes apart, to call a file a transport stream
    if head[:1] == b"\x47" and (ext == ".ts" or head[188:189] == head[376:377] == b"\x47"):
        return ".ts"
    return None


def _ebml_doctype(head: bytes) -> str:
    """What an EBML header calls its document: "webm", "matroska"."""
    el = _ebml_element(head, 0)
    if el is None or el[2] is None:
        return ""
    for eid, start, end in _ebml_children(head, el[1], min(el[1] + el[2], len(head))):
        if eid == _EBML_DOCTYPE:
            return head[start:end].rstrip(b"\0").decode("ascii", "replace")
    return ""


ARCHIVE_EXTS = {".zip", ".cbz", ".rar", ".cbr", ".7z", ".cb7"}


def looks_like_archive(path: Path) -> bool:
    """Whether the file's own bytes are an archive this app can read — by its
    header only, so asking costs one small read and never an extraction."""
    if zipfile.is_zipfile(path):
        return True
    try:
        import py7zr
        if py7zr.is_7zfile(path):
            return True
    except Exception:  # noqa: BLE001 — no reader, or a header nothing can parse
        pass
    try:
        import rarfile
        return bool(rarfile.is_rarfile(path))
    except Exception:  # noqa: BLE001 — the same
        return False


CT_BY_EXT = {
    ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
    ".webp": "image/webp", ".gif": "image/gif", ".avif": "image/avif", ".bmp": "image/bmp",
}


class UnsupportedArchiveError(ValueError):
    """An archive we can't read (unknown format, corrupt file, or no RAR
    backend available) — ingest rejects it and page edits refuse to touch a
    stored leftover rather than overwrite it with a fresh zip."""


# A rename ONTO a file someone is reading is DENIED on Windows: reads are
# lock-free by design, and Python opens a file without sharing the right to
# delete it. Over a network vault that window is wide enough to lose writes —
# a page rewrite lands on an archive the reader may be serving from. The reader
# always finishes, so wait it out instead of failing a write.
class MediaInUseError(PermissionError):
    """A file could not be written or deleted: something still holds it open.

    A PermissionError by inheritance, because that is exactly what Windows
    raises and what every caller already guards against — with a name, so the
    API can answer "close the player" instead of a 500. The holder is nearly
    always our own player, streaming the very episode being replaced."""


_REPLACE_ATTEMPTS = 8


def replace_atomically(tmp: Path, final: Path) -> None:
    try:
        for attempt in range(_REPLACE_ATTEMPTS):
            try:
                os.replace(tmp, final)  # atomic on the same filesystem
                return
            except PermissionError:
                if attempt == _REPLACE_ATTEMPTS - 1:
                    raise MediaInUseError(final.name)
                # growing backoff: a stream that has just ended lets go within a
                # beat, and this is the path a RE-download of an open episode takes
                time.sleep(0.05 * (attempt + 1))
    except BaseException:
        # the copy that could not land is nobody's: left, it is a leftover the
        # next health check reports
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def flush(path: Path) -> None:
    """Put a stored file on the disk itself, not just in the system's memory —
    before anything that relies on it surviving a power cut, like deleting the
    only other copy. On POSIX the directory entry that names it is flushed too;
    NTFS journals names itself, and Windows cannot open a directory to flush."""
    with open(path, "rb+") as fh:  # Windows flushes only through a handle that may write
        os.fsync(fh.fileno())
    if os.name != "nt":
        fd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


# ---- integrity ----------------------------------------------------------
#
# The vault is the source of truth, and until now a sidecar could say only how
# BIG the stored file was — which catches a truncated download and nothing else.
# A digest is what lets the archive answer "is this still what was put here":
# bit rot on a spinning disk, a copy that lost bytes on the way to a backup, a
# network vault that dropped a write.
#
# Deliberately NOT a hash of the pages inside: the zip invariant means a page
# edit rewrites the archive, so the digest describes the FILE, and any rewrite
# stamps a new one alongside the revision it bumps.

DIGEST_CHUNK = 1 << 20


def digest_of(path: Path) -> str:
    """The sha256 of a stored file, streamed — an episode is gigabytes."""
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(DIGEST_CHUNK), b""):
            h.update(block)
    return h.hexdigest()


def content_digest(path: Path) -> str:
    """The sha256 of what a chapter SHOWS, not of the file that holds it.

    Two digests, two jobs. `digest_of` covers every byte, because integrity
    means every byte; this one covers the ordered page images and nothing else,
    because "the same chapter" survives things the file does not: a cbz
    repacked as zip, a different compression level, and above all the
    ComicInfo.xml the app writes into each archive — which is per-entry, so
    two copies of one release under different labels are no longer byte-equal.
    Without this, duplicate detection would have been switched off the moment
    the metadata mirror was switched on.

    Names are excluded deliberately: a renumbered set of the same scans is the
    same content. Each entry's length is folded in, so two pages cannot be
    mistaken for one longer one."""
    if is_video(path):
        return digest_of(path)  # an episode is its file; there is nothing inside
    h = hashlib.sha256()
    try:
        with zipfile.ZipFile(path) as z:
            for name in sorted(
                    (n for n in z.namelist()
                     if not n.endswith("/") and Path(n).suffix.lower() in IMAGE_EXTS),
                    key=natural_key):
                blob = z.read(name)
                h.update(len(blob).to_bytes(8, "big"))
                h.update(blob)
    except (zipfile.BadZipFile, OSError, RuntimeError):
        # unlike `digest_of`, this is a grouping key, not a claim about the
        # bytes — an archive nobody can open simply groups with nothing, and
        # the revision pass is what names it as damaged
        return ""
    return h.hexdigest()


def tmp_path(path: Path) -> Path:
    """The scratch name a `tmp → rename` write goes through. Unique per call:
    a fixed ".tmp" would let two concurrent rewrites of one file interleave
    into a corrupted result — and two PROCESSES on one vault (a second window,
    a dev sidecar) share a fixed name even when each is locked internally."""
    return path.with_name(f"{path.name}.{uuid.uuid4().hex[:8]}.tmp")


def _require_editable(path: Path) -> None:
    if not path.is_file():
        return
    if not zipfile.is_zipfile(path):
        raise UnsupportedArchiveError(
            "this chapter's archive is not a zip — page edits would destroy it")
    try:  # an encrypted or CRC-broken zip passes is_zipfile but reads nowhere
        with zipfile.ZipFile(path) as z:
            bad = z.testzip()
        if bad:
            raise UnsupportedArchiveError(f"this chapter's archive is damaged ({bad})")
    except (RuntimeError, zipfile.BadZipFile) as exc:
        raise UnsupportedArchiveError(f"this chapter's archive cannot be read: {exc}")


# The bytes decide the format — a CDN's content-type (or the name it serves an
# image under) is routinely wrong, and storing WebP bytes as `.jpg` would break
# every external reader.
_MAGIC: tuple[tuple[bytes, str], ...] = (
    (b"\xff\xd8\xff", "jpg"), (b"\x89PNG\r\n\x1a\n", "png"),
    (b"GIF87a", "gif"), (b"GIF89a", "gif"), (b"BM", "bmp"),
)


def sniff_ext(data: bytes) -> str:
    """The image extension the BYTES imply, '' when they are not an image."""
    for magic, ext in _MAGIC:
        if data.startswith(magic):
            return ext
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if len(data) >= 12 and data[4:8] == b"ftyp" and data[8:12].lower().startswith((b"avif", b"avis")):
        return "avif"
    return ""


# What a file's first bytes say it is, where nothing here can store it — the
# refusal has to say what the file IS, or it cannot be converted by hand.
_KINDS: tuple[tuple[int, bytes, str], ...] = (
    (0, b"%PDF", "a PDF document"), (0, b"Rar!", "a RAR archive nothing here can open"),
    (0, b"7z\xbc\xaf\x27\x1c", "a 7z archive nothing here can open"), (257, b"ustar", "a TAR archive"),
    (0, b"\x1f\x8b", "a gzip-compressed file"), (0, b"BZh", "a bzip2-compressed file"),
    (0, b"\xfd7zXZ\x00", "an xz-compressed file"), (0, b"\x28\xb5\x2f\xfd", "a zstd-compressed file"),
    (0, b"AT&TFORM", "a DjVu document"), (0, b"\xd0\xcf\x11\xe0", "an old Office document"),
    (0, b"MZ", "a Windows program"), (0, b"PK\x03\x04", "a zip archive cut short or damaged"),
)


def what_is(path: Path) -> str:
    """What a file holds, by its first bytes, in words: "a PDF document",
    "a web page (the site sent a page instead of the file)"."""
    try:
        with path.open("rb") as fh:
            head = fh.read(512)
    except OSError as exc:
        return f"a file that cannot be read ({exc.strerror or exc})"
    if not head:
        return "an empty file"
    image = sniff_ext(head)
    if image:
        return f"a {image.upper()} image"
    video = video_ext_of(path, ".bin")
    if video:
        return f"a video ({video.lstrip('.')})"
    for at, magic, kind in _KINDS:
        if head[at:at + len(magic)] == magic:
            return kind
    text = head.lstrip(b"\xef\xbb\xbf \t\r\n").lower()
    if text.startswith((b"<!doctype html", b"<html", b"<head", b"<body")):
        return "a web page (the site sent a page instead of the file)"
    if text[:1] in (b"{", b"["):
        return "a JSON reply (the site sent an answer instead of the file)"
    words = head[:160].decode("utf-8", "replace").rstrip("�")  # the cut may split a character
    if "�" not in words and all(c.isprintable() or c in "\t\r\n" for c in words):
        return f"a text file (it begins “{' '.join(words.split())[:60]}”)"
    return f"a file of no format longbox knows (its first bytes: {head[:8].hex(' ')})"


def _entries(src: Path) -> Iterator[tuple[str, bytes]]:
    """Every FILE entry (name, bytes) of a zip/cbz, 7z or rar archive, ONE AT A
    TIME: a large archive is never held in memory whole, only the entry being
    copied. Raises UnsupportedArchiveError when the format can't be read."""
    if zipfile.is_zipfile(src):
        with zipfile.ZipFile(src) as z:
            for info in z.infolist():
                if not info.filename.endswith("/"):
                    yield info.filename, z.read(info.filename)
        return
    try:
        import tempfile

        import py7zr
        if py7zr.is_7zfile(src):
            # py7zr 1.x dropped in-memory readall — extract to a temp dir
            with py7zr.SevenZipFile(src) as z, tempfile.TemporaryDirectory(prefix="lb-7z-") as td:
                z.extractall(td)
                root = Path(td)
                for f in sorted(root.rglob("*")):
                    if f.is_file():
                        yield f.relative_to(root).as_posix(), f.read_bytes()
            return
    except ImportError:
        pass
    except Exception as exc:  # noqa: BLE001 — corrupt/encrypted 7z
        raise UnsupportedArchiveError(f"cannot read the 7z archive: {exc}")
    try:
        import rarfile
        if rarfile.is_rarfile(src):
            with rarfile.RarFile(src) as z:
                for info in z.infolist():
                    if not info.is_dir():
                        yield info.filename, z.read(info)
            return
    except ImportError:
        pass
    except Exception as exc:  # noqa: BLE001 — usually "no unrar/bsdtar backend"
        raise UnsupportedArchiveError(
            f"cannot read the RAR archive ({exc}) — install unrar, or convert the file to zip")
    raise UnsupportedArchiveError(
        f"not an archive longbox reads (zip, cbz, 7z, rar), an image or a video — the file is {what_is(src)}")


def repack_to_zip(src: Path, dst: Path) -> int:
    """Repack ANY supported archive as a plain STORED zip at `dst` (atomic),
    entry names preserved (WebP/AVIF pages convert to a standard format, the
    name keeping its stem). Returns the image-page count. This is how non-zip
    content enters the vault — nothing opaque is ever stored."""
    tmp = tmp_path(dst)
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_STORED) as z:
            for name, data in _entries(src):
                if Path(name).suffix.lower() in _CONVERT_EXTS:
                    data, ext = normalize_page(data, Path(name).suffix)
                    if ext != Path(name).suffix:
                        name = Path(name).with_suffix(ext).as_posix()  # zip names use forward slashes
                z.writestr(name, data)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    replace_atomically(tmp, dst)
    return len(image_entries(dst))


def natural_key(s: str) -> list:
    """Natural sort: 'page2' before 'page10'."""
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s)]


def pack_images(files: list[Path], dst: Path) -> int:
    """A folder of loose images as a plain STORED zip at `dst` (atomic), each
    page under its own name in the order given — the way a folder enters the
    vault. WebP/AVIF pages convert as they would from any archive. Files are
    read one at a time: a folder of large scans never sits in memory whole."""
    tmp = tmp_path(dst)
    taken: set[str] = set()

    def unique(name: str) -> str:
        # `01.webp` converts to `01.jpg` — beside an `01.jpg` of its own, one
        # name would hide the other page from every reader
        stem, ext, n = Path(name).stem, Path(name).suffix, 2
        while name.casefold() in taken:
            name, n = f"{stem}-{n}{ext}", n + 1
        taken.add(name.casefold())
        return name

    try:
        # a page dated before 1980 is still a page: the zip clamps its stamp
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_STORED, strict_timestamps=False) as z:
            for f in files:
                if f.suffix.lower() in _CONVERT_EXTS:
                    data, ext = normalize_page(f.read_bytes(), f.suffix)
                    z.writestr(unique(f.with_suffix(ext).name), data)
                else:
                    z.write(f, unique(f.name))
    except Exception:
        tmp.unlink(missing_ok=True)
        raise
    replace_atomically(tmp, dst)
    return len(files)


def image_entries(path: Path) -> list[str]:
    """The archive's image entries, natural-sorted — the chapter's page order.
    Empty for anything that isn't a readable zip (rar/7z are stored but opaque)."""
    try:
        with zipfile.ZipFile(path) as z:
            return image_names(z)
    except (zipfile.BadZipFile, OSError):
        return []


def image_names(z: zipfile.ZipFile) -> list[str]:
    """An open archive's image entries, in the chapter's page order."""
    return sorted((n for n in z.namelist() if not n.endswith("/") and Path(n).suffix.lower() in IMAGE_EXTS),
                  key=natural_key)


def read_entry(path: Path, name: str) -> tuple[bytes, str]:
    with zipfile.ZipFile(path) as z:
        data = z.read(name)
    return data, CT_BY_EXT.get(Path(name).suffix.lower(), "application/octet-stream")


# A scanned page or a long strip of 150 million pixels is an ordinary thing here,
# where Pillow takes it for an attack: it warns past 89 million and refuses twice
# that, which left such a page without a preview. Past this it warns, and past
# twice this — a gigabyte, decoded — it still refuses.
MOST_PIXELS = 180_000_000


def imaging():
    """Pillow's Image, taken in when a picture is first asked for."""
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = MOST_PIXELS
    return Image


# What IMAGE_EXTS are to Pillow. Left to itself it tries every format it knows on
# whatever a site sent as a picture — FlashPix, TIFF, EPS through Ghostscript —
# and most of the holes found in it are in those. The bytes say which it is, not
# the name: a JPEG called .png still opens.
IMAGE_FORMATS = ("JPEG", "PNG", "WEBP", "GIF", "AVIF", "BMP")


def open_image(data: bytes) -> Picture:
    """A picture from its bytes; raises for anything that is not one of ours."""
    return imaging().open(BytesIO(data), formats=IMAGE_FORMATS)


def thumbnail(data: bytes, width: int, cap: float | None = None) -> bytes | None:
    """A JPEG preview downscaled to `width` — full-size chapter pages are MBs
    each and would choke a 54-tile grid. `cap` crops very TALL pages (webtoon
    strips) to `width × cap` FROM THE TOP so previews keep sane proportions —
    the reader itself never uses it. None when the format can't be decoded
    (the caller falls back to the original bytes)."""
    try:
        Image = imaging()

        with open_image(data) as img:
            # A JPEG decodes straight at a half, quarter or eighth of its size
            # when told the size it is for — never below it, so the LANCZOS pass
            # still has the pixels. Asked for the preview's own proportions: a
            # 4000px cover made into a 420px tile is otherwise decoded whole.
            w0, h0 = img.size
            kept = min(h0, w0 * cap) if cap else h0
            scale = min(width / w0, width * (cap or 4) / kept, 1.0)
            img.draft("RGB", (math.ceil(w0 * scale), math.ceil(h0 * scale)))
            img = img.convert("RGB")
            if cap and img.height > img.width * cap:
                img = img.crop((0, 0, img.width, int(img.width * cap)))
            # LANCZOS: big downscales (covers, pages) stay crisp — the browser's
            # fast-path resampling of full-size originals is what looks pixelated
            img.thumbnail((width, int(width * (cap or 4))), Image.Resampling.LANCZOS)
            out = BytesIO()
            img.save(out, "JPEG", quality=82)
            return out.getvalue()
    except Exception:  # noqa: BLE001 — any decode failure means "serve the original"
        return None


def junk_entry_names(path: Path) -> list[str]:
    """Non-image entry names, without reading their bytes — used to decide
    whether an archive with no pages left still holds something worth keeping."""
    if not path.is_file() or not zipfile.is_zipfile(path):
        return []
    try:
        with zipfile.ZipFile(path) as z:
            return [n for n in z.namelist()
                    if not n.endswith("/") and Path(n).suffix.lower() not in IMAGE_EXTS]
    except (zipfile.BadZipFile, OSError, RuntimeError):
        return []


def _pages_of(path: Path, names: list[str]) -> Iterator[tuple[bytes, str]]:
    """The named pages (bytes, ext) in the order given, read one at a time from
    one open archive — a rewrite holds a single page in memory, not the chapter."""
    with zipfile.ZipFile(path) as z:
        for name in names:
            yield z.read(name), Path(name).suffix


def remove_entries(path: Path, names: set[str]) -> int:
    """Rewrite the archive without `names` (atomic replace); returns the number
    of image pages left."""
    _require_editable(path)
    tmp = tmp_path(path)
    try:
        with zipfile.ZipFile(path) as src, zipfile.ZipFile(tmp, "w", zipfile.ZIP_STORED) as dst:
            for info in src.infolist():
                if info.filename in names:
                    continue
                dst.writestr(info, src.read(info.filename))
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    replace_atomically(tmp, path)
    return len(image_entries(path))


def _norm_ext(ext: str) -> str:
    e = (ext or "").lower().lstrip(".")
    return e if f".{e}" in IMAGE_EXTS else "jpg"


# formats that get converted to a universal one on the way into an archive
_CONVERT_EXTS = {".webp", ".avif"}


def normalize_page(data: bytes, ext: str) -> tuple[bytes, str]:
    """WebP/AVIF pages convert to a standard format as they enter an archive
    (jpg; png when the image carries alpha) — stored chapters stay readable by
    any external reader. Anything undecodable passes through unchanged."""
    e = f".{(ext or '').lower().lstrip('.')}"
    if e not in _CONVERT_EXTS:
        return data, ext
    try:
        with open_image(data) as img:
            alpha = img.mode in ("RGBA", "LA", "PA") or (img.mode == "P" and "transparency" in img.info)
            out = BytesIO()
            if alpha:
                img.convert("RGBA").save(out, "PNG", optimize=True)
                return out.getvalue(), ".png"
            img.convert("RGB").save(out, "JPEG", quality=92)
            return out.getvalue(), ".jpg"
    except Exception:  # noqa: BLE001 — undecodable bytes are stored as-is
        return data, ext


def _write_renumbered(path: Path, pages: Iterable[tuple[bytes, str]], count: int) -> int:
    """Atomically rewrite the archive: `count` pages as sequential zero-padded
    names (001.jpg …) with WebP/AVIF converted to a standard format, and the
    archive's non-image entries (ComicInfo.xml, notes, …) carried over as-is —
    editing pages must never silently drop a translator's files. `pages` is
    consumed as it is written. Returns the pages written."""
    width = max(3, len(str(count)))
    tmp = tmp_path(path)
    written = 0
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_STORED) as z:
            for written, (data, ext) in enumerate(pages, start=1):
                data, ext = normalize_page(data, ext)
                z.writestr(f"{written:0{width}d}.{_norm_ext(ext)}", data)
            if path.is_file():
                with zipfile.ZipFile(path) as src:
                    for info in src.infolist():
                        if not info.filename.endswith("/") and Path(info.filename).suffix.lower() not in IMAGE_EXTS:
                            z.writestr(info.filename, src.read(info.filename))
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    replace_atomically(tmp, path)
    return written


_SEQ_NAME = re.compile(r"^(\d+)\.([A-Za-z0-9]+)$")


def _canonical_width(names: list[str]) -> int:
    """The zero-pad width if `names` is ALREADY this module's own numbering
    (001.jpg, 002.png, … in order), else 0."""
    if not names:
        return 0
    m = _SEQ_NAME.match(names[0])
    if not m:
        return 0
    width = len(m.group(1))
    for i, name in enumerate(names, start=1):
        m = _SEQ_NAME.match(name)
        if not m or len(m.group(1)) != width or int(m.group(1)) != i:
            return 0
    return width


def renumber_and_append(path: Path, extra: Iterable[tuple[bytes, str]], count: int | None = None) -> int:
    """THE way pages are added: the archive ends up with sequential zero-padded
    names (001.jpg …) in the current order, with `extra` (bytes, ext) appended —
    so 'appended' always MEANS last, whatever naming scheme the source site
    used. Creates the archive when missing. Returns the final page count.

    When the archive is already in that canonical form the existing pages are
    NOT decoded and re-written: the file is copied and the new pages appended to
    the copy, which is then swapped in. Same atomicity, but capturing page 300
    of a chapter no longer costs reading 299 pages into memory first.

    `extra` may be read lazily (pages moved from another archive), with `count`
    saying how many it holds; a list needs no count."""
    _require_editable(path)
    names = image_entries(path) if path.is_file() else []
    if count is None:
        extra = list(extra)
        count = len(extra)
    width = _canonical_width(names)
    # a wider page count (999 → 1000) needs the full renumber to stay sorted
    if width and len(names) + count < 10 ** width:
        tmp = tmp_path(path)
        # copyfile, NOT copy2: copy2 carries the source's timestamps over, and
        # an archive that keeps its old mtime after an edit is indistinguishable
        # from one that never changed
        shutil.copyfile(path, tmp)
        try:
            total = len(names)
            with zipfile.ZipFile(tmp, "a", zipfile.ZIP_STORED) as z:
                for total, (data, ext) in enumerate(extra, start=len(names) + 1):
                    data, ext = normalize_page(data, ext)
                    z.writestr(f"{total:0{width}d}.{_norm_ext(ext)}", data)
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
        replace_atomically(tmp, path)
        return total
    if not names:
        return _write_renumbered(path, extra, count)
    # closed on a failure too: an open source would refuse the next edit of it
    with closing(_pages_of(path, names)) as existing:
        return _write_renumbered(path, chain(existing, extra), len(names) + count)


def reorder_entries(path: Path, order: list[int]) -> int:
    """Rewrite the archive with its pages permuted into `order` (indices into
    the current natural page order), renumbered sequentially. `order` must be a
    full permutation — a manual arrangement is explicit, never partial."""
    _require_editable(path)
    names = image_entries(path)
    if sorted(order) != list(range(len(names))):
        raise ValueError("order must be a permutation of the current page indices")
    with closing(_pages_of(path, [names[i] for i in order])) as pages:
        return _write_renumbered(path, pages, len(order))


def move_images(src: Path, dst: Path, names: set[str]) -> tuple[int, int]:
    """Move pages from src to dst (dst created/renumbered via
    renumber_and_append). Dst is written FIRST, then src drops the pages — a
    crash in between duplicates pages instead of losing them.
    Returns (pages left in src, pages now in dst)."""
    picked = [n for n in image_entries(src) if n in names]
    with closing(_pages_of(src, picked)) as pages:
        dst_count = renumber_and_append(dst, pages, len(picked))
    src_left = remove_entries(src, names)
    return src_left, dst_count
