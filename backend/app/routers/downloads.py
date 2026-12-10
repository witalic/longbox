"""The armed-download lifecycle (design/state-model.md §9).

The human arms ONE next download for a specific chapter; when the download
STARTS in the embedded browser the arm is consumed and the chapter binding is
claimed immediately — so the user can arm the next chapter and download in
parallel. The shell reports progress while the file streams, then hands the
finished temp file over for ingest. A download nobody armed, whatever the file,
lands in the library's downloads folder (library/loose.py).
"""
from __future__ import annotations

import logging
import os
import re
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import NoReturn
from urllib.parse import unquote, urlsplit

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, PrivateAttr

from ..library import history, media
from ..library.loose import LooseFile
from ..library.models import TitleOut
from ..library.service import Library
from ..library.vault import PARTIAL_DIR

router = APIRouter(prefix="/api/downloads")
log = logging.getLogger("longbox")

ARM_TTL_SECONDS = 15 * 60
KEEP_ITEMS = 20  # downloads the window follows, past the unfinished ones: what ended is the history's
# a transfer that has said nothing for this long is not moving, whatever it last said
STALLED_S = 5

# The armed-download slot and the items map are app-global mutable state hit
# from the threadpool — consume-the-arm must be atomic or two started downloads
# both claim the same chapter.
_DL_LOCK = threading.Lock()


class ArmIn(BaseModel):
    titleId: str
    num: str
    lang: str = ""
    group: str = ""
    # The entry is named after the file the download arrives as: beside `num`
    # when one is given (its title), as the label itself when not.
    fileName: bool = False


class Resume(BaseModel):
    """What it takes to pick a transfer up where it stopped.

    The shell hands these over when a download is interrupted; Electron needs
    every one of them to re-open the same byte range on the same file. Without
    the validators the server would happily answer from byte 0 into a file that
    already holds half the episode."""
    path: str = ""            # the partial file, still on disk (absolute on the wire, see _stored)
    urlChain: list[str] = []  # the redirects it went through, in order
    offset: int = 0           # bytes already on disk
    total: int = 0
    eTag: str = ""
    lastModified: str = ""


class DownloadItem(BaseModel):
    id: str
    titleId: str
    num: str
    lang: str = ""
    group: str = ""
    filename: str = ""
    fileUrl: str = ""
    pageUrl: str = ""
    received: int = 0
    total: int = 0
    # downloading | done | failed | interrupted (stopped, and resumable)
    state: str = "downloading"
    error: str = ""
    resume: Resume | None = None
    loose: bool = False  # nobody armed it: it goes to the library's downloads folder
    speed: int = 0       # bytes a second, as the shell last measured it
    seconds: float = 0   # how long it moved, up to its last rest — a pause is not counted
    _since: float | None = PrivateAttr(None)  # when it began or was picked up; None while it rests
    _heard: float = PrivateAttr(0)            # its last progress

    def go(self) -> None:
        self._since = self._heard = time.monotonic()

    def rest(self) -> None:
        if self._since is not None:
            self.seconds += time.monotonic() - self._since
        self._since = None


class DownloadsOut(BaseModel):
    armed: ArmIn | None = None
    items: list[DownloadItem] = []


def _lib(request: Request) -> Library:
    return request.app.state.library


# Unfinished transfers OUTLIVE the app: a download interrupted by a quit is
# remembered on disk, with everything needed to resume it, so the next launch
# can offer to carry on instead of silently having lost the bytes.
_INTERRUPTED = "interrupted_downloads"


# A record names its partial file the way every path in the vault is written:
# relative to the vault (CLAUDE.md, "The vault is home"). The shell speaks in
# absolute paths, so a record is resolved against the vault open NOW when it is
# read — a vault moved, or opened from another computer under another drive
# letter, finds its transfers where they are. The partial file always lives in
# PARTIAL_DIR, so a record an older build wrote with a whole path is read by the
# file's name.
def _file_name(path: str) -> str:
    return re.split(r"[\\/]", path)[-1]  # a Windows path read on macOS too


def _stored(item: DownloadItem) -> dict:
    row = item.model_dump()
    if item.resume and item.resume.path:
        row["resume"]["path"] = f"{PARTIAL_DIR}/{_file_name(item.resume.path)}"
    return row


def _here(lib: Library, row: dict) -> dict:
    resume = row.get("resume")
    at = resume.get("path") if isinstance(resume, dict) else None
    if isinstance(at, str) and at:
        where = lib.vault.root.joinpath(*PARTIAL_DIR.split("/"), _file_name(at))
        row = {**row, "resume": {**resume, "path": str(where)}}
    return row


def _load_interrupted(lib: Library) -> list[DownloadItem]:
    out: list[DownloadItem] = []
    for row in lib.state.rows(_INTERRUPTED):
        try:
            out.append(DownloadItem.model_validate(_here(lib, row) if isinstance(row, dict) else row))
        except ValueError:
            continue  # a record from an older shape is not worth a crash
    return out


def _save_interrupted(request: Request) -> None:
    """The transfers waiting to be picked up, kept in the vault they are for."""
    keep = [i for i in _items(request).values() if i.state == "interrupted"]
    with _lib(request).state.edit(_INTERRUPTED) as rows:
        rows[:] = [_stored(i) for i in keep]


def _items(request: Request) -> dict[str, DownloadItem]:
    with _DL_LOCK:
        if not hasattr(request.app.state, "downloads"):
            # what a previous run left unfinished is part of the list from the
            # first request, not something the UI has to ask for separately
            request.app.state.downloads = {i.id: i for i in _load_interrupted(_lib(request))}
        return request.app.state.downloads


def _armed(request: Request) -> ArmIn | None:
    """The live arm, expiring a stale one. EVERY reader and writer of the slot
    holds _DL_LOCK: the panel polls this once a second, so an expiry racing a
    fresh arm would clear the arm the user JUST made — and the next download
    would be refused as unarmed with nothing on screen to explain it."""
    with _DL_LOCK:
        state = getattr(request.app.state, "armed_download", None)
        if state is None:
            return None
        if time.monotonic() - state["at"] > ARM_TTL_SECONDS:
            # clear only what we just judged stale, never a newer arm
            if getattr(request.app.state, "armed_download", None) is state:
                request.app.state.armed_download = None
            return None
        return state["arm"]


@router.post("/arm", response_model=DownloadsOut)
def arm(request: Request, body: ArmIn) -> DownloadsOut:
    if _lib(request).get(body.titleId) is None:
        raise HTTPException(status_code=404, detail="title not found")
    if not body.num.strip() and not body.fileName:
        raise HTTPException(status_code=422, detail="a chapter number is required")
    with _DL_LOCK:
        request.app.state.armed_download = {"arm": body, "at": time.monotonic()}
    return state_out(request)


@router.get("", response_model=DownloadsOut)
def state_out(request: Request) -> DownloadsOut:
    items = list(_items(request).values())
    items.reverse()  # newest first
    for i in items:
        if i.state != "downloading" or time.monotonic() - i._heard > STALLED_S:
            i.speed = 0
    return DownloadsOut(armed=_armed(request), items=items)


@router.delete("/arm", status_code=204)
def disarm(request: Request) -> Response:
    with _DL_LOCK:
        request.app.state.armed_download = None
    return Response(status_code=204)


# ---- the library's downloads folder: what came with nothing armed ----
# Declared before the `/{download_id}` routes, which would take these paths.

@router.get("/files", response_model=list[LooseFile])
def loose_files(request: Request) -> list[LooseFile]:
    return _lib(request).loose.files()


@router.get("/files/count")
def loose_count(request: Request) -> dict[str, int]:
    """How many files wait — what the activity corner shows, without listing them."""
    return {"n": _lib(request).loose.count()}


@router.delete("/files", status_code=204)
def drop_loose_file(request: Request, name: str) -> Response:
    if not _lib(request).loose.remove(name):
        raise HTTPException(status_code=404, detail="that file is no longer in the library's downloads")
    return Response(status_code=204)


class FolderOut(BaseModel):
    path: str


@router.get("/folder", response_model=FolderOut)
def loose_folder(request: Request) -> FolderOut:
    """Where the folder is, for the system's file manager — as the library's
    own path spells it (a mapped drive stays a drive letter)."""
    folder = _lib(request).vault.make_dir(_lib(request).loose.folder)
    return FolderOut(path=os.path.abspath(folder))


class InterruptIn(BaseModel):
    reason: str = ""
    resume: Resume | None = None


@router.post("/{download_id}/interrupted", response_model=DownloadItem)
def interrupted(request: Request, download_id: str, body: InterruptIn) -> DownloadItem:
    """A transfer stopped with bytes on disk — quitting mid-download, a dropped
    connection. Remembered ACROSS RUNS: the record carries the chapter it was
    bound to and the offset it reached, so resuming is a continuation and not a
    fresh guess."""
    item = _item_or_404(request, download_id)
    if item.state != "downloading":
        raise HTTPException(status_code=409, detail="that download is not running")
    item.rest()
    item.state = "interrupted"
    item.error = body.reason or "stopped"
    item.resume = body.resume
    _save_interrupted(request)
    return item


@router.post("/{download_id}/resumed", response_model=DownloadItem)
def resumed(request: Request, download_id: str) -> DownloadItem:
    """A paused or interrupted transfer picked up again by the shell. The SAME
    record carries on: the entry it claims was claimed when it first started,
    so nothing is armed for it."""
    item = _item_or_404(request, download_id)
    if item.state != "interrupted":
        raise HTTPException(status_code=409, detail="that download is not waiting to be picked up")
    if not item.loose and _lib(request).get(item.titleId) is None:
        raise HTTPException(status_code=404, detail="that title is gone")
    item.state = "downloading"
    item.error = ""
    item.go()
    _save_interrupted(request)
    return item


@router.delete("/{download_id}", status_code=204)
def forget(request: Request, download_id: str) -> Response:
    """Drop a download from the list. Stopping one is the shell's job (it owns
    the transfer); this removes the record afterwards — and clears a failed one
    the human has read. Declared AFTER /arm: a wildcard swallows it otherwise."""
    dropped = _items(request).pop(download_id, None)
    if dropped is not None and dropped.state in ("downloading", "interrupted"):
        _ended(request, dropped, "stopped")
    if dropped is not None and dropped.state == "interrupted":
        _save_interrupted(request)
    return Response(status_code=204)


def _ended(request: Request, item: DownloadItem, state: history.Outcome, why: str = "") -> None:
    """A download that is over, in Activity's history."""
    lib = _lib(request)
    item.rest()
    title = None if item.loose else lib.get(item.titleId)
    site = urlsplit(item.pageUrl or item.fileUrl).hostname or ""
    lib.history.add_download(history.Download(
        id=item.id, at=history.now(), state=state, titleId=item.titleId, title=title.title if title else "",
        num=item.num, lang=item.lang, file=item.filename, pageUrl=item.pageUrl, site=site.removeprefix("www."),
        size=item.received, seconds=round(item.seconds, 1), why=why))


def _entry_name(filename: str, file_url: str) -> str:
    """What a file arrived as, as an entry's name: its name without the type."""
    name = filename or unquote(Path(file_url.split("?")[0]).name)
    return Path(name).stem.strip() or "Untitled"


class StartIn(BaseModel):
    filename: str = ""
    fileUrl: str = ""
    pageUrl: str = ""


@router.post("/start", response_model=DownloadItem)
def start(request: Request, body: StartIn) -> DownloadItem:
    """A download began in the browser: consume the arm and CLAIM the chapter
    binding right now — the next chapter can be armed in parallel. With nothing
    armed it goes to the library's downloads folder."""
    with _DL_LOCK:  # observe + consume the arm as one step
        state = getattr(request.app.state, "armed_download", None)
        fresh = state is not None and time.monotonic() - state["at"] <= ARM_TTL_SECONDS
        armed = state["arm"] if fresh else None
        if fresh:
            request.app.state.armed_download = None
    if armed is not None:
        num = armed.num.strip()
        if armed.fileName:
            # the name is known now, not when the file lands: the entry is
            # made under it, so the list shows it while it arrives
            name = _entry_name(body.filename, body.fileUrl)
            _lib(request).name_entry(armed.titleId, num=num or name, lang=armed.lang,
                                     group=armed.group, title=name if num else "")
            num = num or name
        item = DownloadItem(
            id=uuid.uuid4().hex[:12], titleId=armed.titleId, num=num,
            lang=armed.lang, group=armed.group,
            filename=body.filename, fileUrl=body.fileUrl, pageUrl=body.pageUrl,
        )
    else:
        name = body.filename or Path(body.fileUrl.split("?")[0]).name
        item = DownloadItem(id=uuid.uuid4().hex[:12], titleId="", num="", loose=True,
                            filename=name, fileUrl=body.fileUrl, pageUrl=body.pageUrl)
    item.go()
    items = _items(request)
    items[item.id] = item
    # the oldest that are over; a paused one is not, and its bytes are kept for it
    over = [key for key, it in items.items() if it.state in ("done", "failed")]
    for key in over[:max(0, len(items) - KEEP_ITEMS)]:
        items.pop(key)
    return item


def _item_or_404(request: Request, download_id: str) -> DownloadItem:
    item = _items(request).get(download_id)
    if item is None:
        raise HTTPException(status_code=404, detail="unknown download")
    return item


class ProgressIn(BaseModel):
    received: int = 0
    total: int = 0
    speed: int = 0


@router.post("/{download_id}/progress", response_model=DownloadItem)
def progress(request: Request, download_id: str, body: ProgressIn) -> DownloadItem:
    item = _item_or_404(request, download_id)
    item.received = body.received
    item.total = body.total
    item.speed = body.speed
    item._heard = time.monotonic()
    return item


class CompleteIn(BaseModel):
    # A local temp path written by OUR shell process; the API is loopback-only
    # and guarded by the per-launch token, so the path is trusted input here.
    path: str


@router.post("/{download_id}/complete", response_model=TitleOut | LooseFile)
def complete(request: Request, download_id: str, body: CompleteIn) -> TitleOut | LooseFile:
    item = _item_or_404(request, download_id)
    src = Path(body.path)
    if not src.is_file():
        item.state = "failed"
        item.error = "downloaded file not found"
        _ended(request, item, "failed", item.error)
        raise HTTPException(status_code=400, detail=item.error)
    item.rest()  # storing it is not the transfer
    size = src.stat().st_size
    item.received = item.total = size
    if item.loose:
        try:
            kept = _lib(request).loose.take(src, item.filename or src.name, item.fileUrl, item.pageUrl)
        except Exception as exc:  # noqa: BLE001 — the row says why, rather than stand at 100% for good
            log.exception("a download could not be kept")
            _refused(request, item, src, f"it could not be kept: {exc}", 500)
        item.filename = kept.name  # the name it is kept under, ` (2)` and all
        item.state = "done"
        _ended(request, item, "done")
        return kept
    # pages/size are stamped by the vault at ingest, from the stored zip
    sidecar = {
        "fileUrl": item.fileUrl,
        "pageUrl": item.pageUrl,
        "filename": item.filename or src.name,
        "downloadedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    try:
        result = _lib(request).attach_chapter_media(
            item.titleId, num=item.num, lang=item.lang, group=item.group,
            src=src, sidecar=sidecar,
        )
    except media.UnsupportedArchiveError as exc:
        _refused(request, item, src, str(exc), 422)
    except media.MediaInUseError as exc:
        # re-downloading the episode that is playing: the old file is still held
        _refused(request, item, src, f"“{exc}” is open right now — close the player on this "
                                     f"entry and download it again", 409)
    except Exception as exc:  # noqa: BLE001 — whatever went wrong, the bytes are not lost to it
        log.exception("an armed download could not be stored")
        _refused(request, item, src, f"it could not be stored: {exc}", 500)
    if result is None:
        _refused(request, item, src, "its title is no longer in the library", 404)
    item.state = "done"
    _ended(request, item, "done")
    log.info("download %s stored in %s (%.1f MB)", item.filename or src.name, item.titleId, size / 1e6)
    return result


def _refused(request: Request, item: DownloadItem, src: Path, why: str, status: int) -> NoReturn:
    """A download that came whole and was not stored is not thrown away: it
    waits in the library's downloads folder, to be converted or filed by hand.
    (The shell drops the file it handed over; a file moved out is not there.)"""
    item.state = "failed"
    item.error = why
    log.warning("download %s refused: %s", item.filename or src.name, why)
    if src.is_file():
        try:
            kept = _lib(request).loose.take(src, item.filename or src.name, item.fileUrl, item.pageUrl)
            item.error = f"{why}. Kept in the library's downloads as “{kept.name}”"
        except Exception:  # noqa: BLE001 — the reason still stands, the file is the shell's again
            log.exception("a refused download could not be kept")
    _ended(request, item, "failed", item.error)
    raise HTTPException(status_code=status, detail=item.error)


class FailedIn(BaseModel):
    reason: str = ""


@router.post("/{download_id}/failed", response_model=DownloadItem)
def failed(request: Request, download_id: str, body: FailedIn) -> DownloadItem:
    item = _item_or_404(request, download_id)
    if item.state != "failed":
        item.state = "failed"
        item.error = body.reason or "interrupted"
        if item.error == "cancelled":  # the owner's Stop: it is forgotten next
            _ended(request, item, "stopped")
        else:
            _ended(request, item, "failed", item.error)
    return item
