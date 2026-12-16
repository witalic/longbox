"""Library endpoints: queries, draft commits (meta layers), the write-through
user layer, and cover bytes. See design/state-model.md §12 for the surface.
"""
from __future__ import annotations

import base64
import binascii
import os
import re
import tempfile
import time
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from ..library import fields, media
from ..library.models import (
    Bookmark, BrowseGroup, CustomFieldDef, DraftIn, FacetCounts, Source, TitleOut, UserPatch,
)
from ..library.media import MediaInUseError
from ..library.operations import CHAPTER_FIELDS
from ..library.service import Library
from ..library.vault import MAX_COVERS, ShelfMoveError, UnreadableDocument, safe_id
from ..passes import _pass
from ..scraper.covers import fetch_cover
from ..scraper.models import domain_key

router = APIRouter(prefix="/api")

# derived from the ONE map in media.py (which stores the files), so a new format
# cannot land in a router and miss the module that actually writes it
_CT_BY_EXT = {ext.lstrip("."): ct for ext, ct in media.CT_BY_EXT.items()}
_EXT_BY_CT: dict[str, str] = {}
for _ext, _ct in media.CT_BY_EXT.items():
    _EXT_BY_CT.setdefault(_ct, _ext.lstrip("."))  # first spelling wins: jpeg -> jpg
_EXT_BY_CT["image/jpg"] = "jpg"  # some sites serve this non-standard type
_MAX_COVER_BYTES = 8 * 1024 * 1024
_MAX_PAGE_BYTES = 24 * 1024 * 1024  # a single manga page; webtoon strips get large
# The client posts a page view's images in small batches; a request far beyond
# that is either a bug or an attempt to make the sidecar buffer gigabytes.
_MAX_PAGES_PER_CAPTURE = 32


def _lib(request: Request) -> Library:
    return request.app.state.library


def _by_field(pairs: list[str]) -> dict[str, tuple[str, ...]]:
    """`field:value` strings into {field id: (values, …)}.

    The FIRST colon separates: a field id never contains one, a tag well might.
    An id no longer in the registry is dropped rather than refused — a filter
    saved before a custom field was deleted must not 400 the whole library."""
    out: dict[str, list[str]] = {}
    for pair in pairs:
        fid, sep, value = pair.partition(":")
        if sep and value and fid in fields.by_id():
            out.setdefault(fid, []).append(value)
    return {k: tuple(v) for k, v in out.items()}


def _selection(search: str | None, progress: str | None, fav: bool,
               min_rating: int | None, f: list[str], nf: list[str]) -> dict:
    return {
        "search": search, "progress": progress, "fav": fav or None, "min_rating": min_rating,
        "include": _by_field(f), "exclude": _by_field(nf),
    }


class FieldOut(BaseModel):
    """A metadata field as the UI needs to know it. Served so that a field the
    app gains — or the user defines — is rendered without a frontend change."""
    id: str
    label: str
    type: str
    control: str
    builtin: bool
    required: bool
    editable: bool
    facet: bool
    placeholder: str
    group: str  # which block of the editor draws it


@router.get("/fields", response_model=list[FieldOut])
def list_fields() -> list[FieldOut]:
    return [FieldOut(id=f.id, label=f.label, type=f.type, control=f.control,
                     builtin=f.builtin, required=f.required, editable=f.editable,
                     facet=f.facet, placeholder=f.placeholder, group=f.group)
            for f in fields.registry()]


@router.get("/fields/usage")
def field_usage(request: Request) -> dict[str, int]:
    """Titles holding a value, per field, across the whole library — never just
    the page the browser is showing."""
    return _lib(request).field_usage()


class FieldIn(BaseModel):
    """A field definition as the user writes it. `id` comes from the path."""
    label: str
    type: str = "text"
    # What a list is folded into text with when the TYPE changes, and what a
    # text is split back on. Only the person changing it knows what the values
    # look like, so it travels with the change rather than being assumed here.
    join: str = ", "
    facet: bool = True
    multiline: bool = False
    placeholder: str = ""


_FIELD_ID = re.compile(r"^[a-z][a-z0-9_]{0,31}$")
# boolean is deferred with its tri-state filter (design/metadata-model.md §8)
_FIELD_TYPES = ("text", "description", "number", "list", "date")


def _save_fields(lib: Library, defs: list[CustomFieldDef]) -> None:
    lib.vault.save_custom_fields(defs)
    fields.set_custom(defs)


@router.put("/fields/{field_id}", response_model=list[FieldOut])
def put_field(field_id: str, body: FieldIn, request: Request) -> list[FieldOut]:
    """Define a field, or change one. Renaming the LABEL is free; the id is the
    key every stored value hangs on, so it is fixed at creation."""
    if not _FIELD_ID.match(field_id):
        raise HTTPException(400, "a field id is lowercase letters, digits and _")
    # a chapter's language, group and section are fields the Metadata view and
    # the rules already know by these names
    if field_id in {f.id for f in fields.BUILTIN} | set(CHAPTER_FIELDS):
        raise HTTPException(409, f"{field_id} is a built-in field")
    if body.type not in _FIELD_TYPES:
        raise HTTPException(400, f"type must be one of {', '.join(_FIELD_TYPES)}")
    if not body.label.strip():
        raise HTTPException(400, "a field needs a label")
    lib = _lib(request)
    defs = [d for d in lib.vault.custom_fields() if d.id != field_id]
    was = next((d for d in lib.vault.custom_fields() if d.id == field_id), None)
    # Number and date can be LEFT but never ENTERED. A field is a number because
    # it was created as one; letting arbitrary text be declared one is the same
    # category error as calling a list of names a number, and no amount of
    # checking the current values makes the type honest afterwards.
    if was is not None and was.type != body.type and body.type in ("number", "date"):
        raise HTTPException(409, f"a {was.type} field cannot become a {body.type} — "
                                 f"create the field as a {body.type} instead")
    # Joining is only reversible while no value contains the separator: a list
    # folded on the wrong one cannot be unfolded afterwards. Checked BEFORE the
    # definition is written — a refusal that leaves the field saying "text" over
    # a list is the incoherent state this whole rule exists to prevent.
    if was is not None and was.type == "list" and body.type != "list":
        clash = lib.join_conflicts(field_id, body.join)
        if clash["total"]:
            shown = "; ".join(f"{e['title']}: {e['value']}" for e in clash["examples"])
            raise HTTPException(
                409, f"{clash['total']} title(s) hold a value containing "
                     f"“{body.join}”, so joining on it could not be undone "
                     f"— {shown}")

    defs.append(CustomFieldDef(id=field_id, label=body.label.strip(), type=body.type,
                               # stored as asked: prose suspends the flag, it
                               # does not erase it, so turning the field back
                               # into text restores what you had
                               facet=body.facet,
                               multiline=body.type == "description",
                               placeholder=body.placeholder))
    _save_fields(lib, defs)
    # The definition and the data move together, and only where a list is on one
    # side is there anything to move. Asked of the index first, so a save that
    # changes nothing does not claim the pass slot or leave a line in its log.
    if (Library.retype_moves_data(was.type if was else body.type, body.type)
            and lib.retype_candidates(field_id, body.type, body.join)):
        with _pass(lib, f"converting {body.label.strip()}", "retype") as (progress, stop):
            lib.retype_field(field_id, body.type, body.join, progress=progress, stop=stop)
    return list_fields()


@router.delete("/fields/{field_id}", response_model=list[FieldOut])
def delete_field(field_id: str, request: Request, values: bool = False) -> list[FieldOut]:
    """Stop offering a field.

    By default the VALUES stay in the vault: deleting a definition is not a
    licence to shred what the user typed, and re-adding it brings them back.
    `values=true` is the other thing someone might mean — take the data with
    it — and it has to be asked for."""
    lib = _lib(request)
    defs = lib.vault.custom_fields()
    if not any(d.id == field_id for d in defs):
        raise HTTPException(404, "no such custom field")
    if values:
        # asked for explicitly, and only then: the default remains that removing
        # a definition is not a licence to shred what the user typed
        with _pass(lib, f"clearing {field_id}", "clear") as (progress, stop):
            lib.clear_field(field_id, progress=progress, stop=stop)
    _save_fields(lib, [d for d in defs if d.id != field_id])
    return list_fields()


@router.get("/library")
def list_library(
    request: Request,
    search: str | None = None,
    progress: str | None = None,
    fav: bool = False,
    min_rating: int | None = None,
    sort: str = "updated",
    f: list[str] = Query(default=[], description="include, as field:value"),
    nf: list[str] = Query(default=[], description="exclude, as field:value"),
) -> Response:
    """The cards (TitleCard) of the titles a selection holds — a list never
    carries chapters; a title is opened whole (`/titles/{id}`, `/library/titles`)."""
    sel = _selection(search, progress, fav, min_rating, f, nf)
    return Response(content=_lib(request).cards(sort=sort, **sel), media_type="application/json")


class RevsIn(BaseModel):
    ids: list[str]


@router.post("/library/revs")
def library_revs(request: Request, body: RevsIn) -> dict[str, int]:
    """Where the titles a window holds whole are now — it fetches again only
    the ones that moved, and lets go of the ones that are gone."""
    return _lib(request).index.revs(body.ids)


@router.get("/library/titles", response_model=list[TitleOut])
def library_titles(request: Request, ids: list[str] = Query(default=[])) -> list[TitleOut]:
    """Whole titles, for the ones a list shows open (the detailed rows)."""
    return _lib(request).get_many(ids[:100])


@router.get("/library/count")
def library_count(request: Request) -> dict[str, int]:
    """How many titles the library holds, unfiltered — the header's denominator.
    Counting rows beats listing them just to read a length. `epoch` moves with
    every change to the index: a window that has a list asks this instead of
    reloading it."""
    lib = _lib(request)
    epoch = lib.index.epoch  # read first: a change made during the count reads as a change
    return {"total": lib.count(), "epoch": epoch}


@router.get("/library/facets", response_model=FacetCounts)
def library_facets(
    request: Request,
    search: str | None = None,
    progress: str | None = None,
    fav: bool = False,
    min_rating: int | None = None,
    f: list[str] = Query(default=[], description="include, as field:value"),
    nf: list[str] = Query(default=[], description="exclude, as field:value"),
) -> FacetCounts:
    """Linked facet counts for the CURRENT selection (no params = the full vocab)."""
    sel = _selection(search, progress, fav, min_rating, f, nf)
    return _lib(request).facets(sel)


@router.get("/titles/{title_id}", response_model=TitleOut)
def get_title(request: Request, title_id: str) -> TitleOut:
    title = _lib(request).get(title_id)
    if title is None:
        raise HTTPException(status_code=404, detail="title not found")
    return title


@router.get("/titles/{title_id}/folder")
def title_folder(request: Request, title_id: str) -> dict:
    """The folder the title lives in, for the shell to open — the vault's own
    copy, never the place its files were imported from."""
    path = _lib(request).vault.title_dir(title_id)
    if path is None:
        raise HTTPException(status_code=404, detail="title not found")
    # as the library was picked — resolving would turn a mapped drive into its share
    return {"path": os.path.abspath(path)}


@router.post("/titles", response_model=TitleOut, status_code=201)
def create_title(request: Request, draft: DraftIn) -> TitleOut:
    """Commit a NEW draft into the vault."""
    if not draft.meta.title.strip():
        raise HTTPException(status_code=422, detail="a title is required")
    return _lib(request).create(draft)


@router.put("/titles/{title_id}", response_model=TitleOut)
def commit_title(request: Request, title_id: str, draft: DraftIn) -> TitleOut:
    """Commit a draft into an existing title (meta layers only; the user layer
    is untouchable from this path by construction)."""
    try:
        updated = _lib(request).commit(title_id, draft)
    except MediaInUseError:
        # a new type moves the title's folder, and Windows will not move a
        # folder while one of its files is open — nothing was changed
        raise HTTPException(409, "a file of this title is open right now — close the player or the "
                                 "reader on it, then save again")
    except ShelfMoveError as e:
        raise HTTPException(409, f"{e} — nothing was changed")
    if updated is None:
        raise HTTPException(status_code=404, detail="title not found")
    return updated


@router.patch("/titles/{title_id}/user", response_model=TitleOut)
def patch_user(request: Request, title_id: str, patch: UserPatch) -> TitleOut:
    """Instant write-through: favorite, rating, per-chapter read state, where
    each entry was left and when it was opened, how the reader shows it."""
    title = _lib(request).patch_user(title_id, patch)
    if title is None:
        raise HTTPException(status_code=404, detail="title not found")
    return title


@router.delete("/titles/{title_id}", status_code=204)
def delete_title(request: Request, title_id: str) -> Response:
    if not _lib(request).delete(title_id):
        raise HTTPException(status_code=404, detail="title not found")
    return Response(status_code=204)


# ---- covers ----

class CoverIn(BaseModel):
    """Cover bytes captured in the page's context (the mandatory path — it sees
    exactly what the user sees, with the page's cookies), or a URL for the
    server-side fallback fetch when no page context is available."""
    data: str = ""         # base64 image bytes (page-context capture)
    contentType: str = ""  # e.g. "image/jpeg" (with `data`)
    sourceUrl: str = ""    # where the bytes came from (provenance)
    url: str = ""          # fallback: fetch this URL server-side
    referer: str = ""      # fallback: send this page's origin as Referer
    append: bool = False   # add another cover instead of replacing the first


@router.get("/titles/{title_id}/cover")
def get_cover(request: Request, title_id: str, w: int = 0, i: int = 0, v: str = ""):
    """One cover; `i` is its position in the title's list (0 = the one every
    older URL means). `w` > 0 serves a cached high-quality downscale — the URL
    is versioned by mtime, so long client caching is safe."""
    _lib(request).previews.aside()
    width = min(max(w, 0), 1024) or None
    slot = min(max(i, 0), MAX_COVERS - 1)
    if width:
        got = _lib(request).cover_thumb(title_id, width, slot, v)
        if got is None:
            raise HTTPException(status_code=404, detail="no cover")
        data, ct = got
        return Response(content=data, media_type=ct, headers=_versioned(v))
    path = _lib(request).vault.cover_path(title_id, slot)
    if path is None:
        raise HTTPException(status_code=404, detail="no cover")
    ext = path.suffix.lstrip(".").lower()
    return FileResponse(path, media_type=_CT_BY_EXT.get(ext, "application/octet-stream"))


@router.post("/titles/{title_id}/cover", response_model=TitleOut)
def set_cover(request: Request, title_id: str, body: CoverIn) -> TitleOut:
    if body.data:
        ext = _EXT_BY_CT.get(body.contentType.split(";")[0].strip().lower())
        if ext is None:
            raise HTTPException(status_code=422, detail="unsupported cover content type")
        try:
            data = base64.b64decode(body.data, validate=True)
        except (binascii.Error, ValueError):
            raise HTTPException(status_code=422, detail="invalid base64 cover data")
        if not data or len(data) > _MAX_COVER_BYTES:
            raise HTTPException(status_code=422, detail="cover is empty or too large")
        source = body.sourceUrl
    elif body.url:
        got = fetch_cover(body.url, referer=body.referer)
        if got is None:
            raise HTTPException(status_code=502, detail="could not fetch the cover")
        data, ext = got
        source = body.url
    else:
        raise HTTPException(status_code=422, detail="either data or url is required")
    title = _lib(request).set_cover(title_id, data, ext, source, append=body.append)
    if title is None:
        raise HTTPException(status_code=404, detail="title not found")
    return title


@router.delete("/titles/{title_id}/cover", response_model=TitleOut)
def delete_cover(request: Request, title_id: str,
                 i: int | None = Query(default=None, ge=0)) -> TitleOut:
    """Remove one cover by position, or — with no `i` — every cover the title
    has. Only an ABSENT `i` means all of them: a client's off-by-one arriving as
    -1 would otherwise wipe the lot."""
    title = _lib(request).delete_cover(title_id, i)
    if title is None:
        raise HTTPException(status_code=404, detail="title not found")
    return title


class CoverOrderIn(BaseModel):
    """The covers' new order, as their CURRENT positions. Positions left out keep
    their relative order at the end — a stale list may reorder, never delete."""
    order: list[int] = Field(default_factory=list, max_length=MAX_COVERS)


@router.put("/titles/{title_id}/covers", response_model=TitleOut)
def reorder_covers(request: Request, title_id: str, body: CoverOrderIn) -> TitleOut:
    title = _lib(request).reorder_covers(title_id, body.order)
    if title is None:
        raise HTTPException(status_code=404, detail="title not found")
    return title


# ---- chapter media: pages inside the downloaded archive ----

@router.post("/titles/{title_id}/chapters/import", response_model=TitleOut)
async def import_chapter_archive(
    request: Request, title_id: str, num: str = "", lang: str = "", group: str = "",
    filename: str = "", url: str = "", chapter_id: str = "", section: str = "",
) -> TitleOut:
    """Attach an ALREADY-downloaded archive from disk: the raw file bytes come
    in the body, the chapter identity in the query — either an exact
    `chapter_id` (attach/replace on an existing row) or num/lang/group (matched,
    created when missing). `url` records the chapter's source link on the row,
    `section` the part of the work it belongs to."""
    if not num.strip() and not chapter_id:
        raise HTTPException(status_code=422, detail="a chapter number (or chapter_id) is required")
    tmp = tempfile.NamedTemporaryFile(prefix="longbox-import-", suffix=Path(filename).suffix or ".zip", delete=False)
    started = time.monotonic()
    try:
        # streamed to disk, never buffered: a 2 GB archive must not become 2 GB
        # of process memory just to be written out again
        size = 0
        async for chunk in request.stream():
            size += len(chunk)
            tmp.write(chunk)
        tmp.close()
        if not size:
            raise HTTPException(status_code=422, detail="an archive file is required")
        src = Path(tmp.name)
        # pages/size are stamped by the vault at ingest, from the stored zip
        sidecar = {
            "fileUrl": "", "pageUrl": "", "filename": filename or src.name,
            "importedFrom": "local",
            "downloadedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        try:
            # repacking an archive is seconds of CPU and disk under a title lock:
            # on the event loop it would stall every other request in the app
            result = await run_in_threadpool(
                _lib(request).attach_chapter_media,
                title_id, num=num, lang=lang, group=group, src=src, sidecar=sidecar,
                url=url, chapter_id=chapter_id, section=section)
        except media.UnsupportedArchiveError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        if result is None:
            raise HTTPException(status_code=404, detail="title or chapter not found")
        num = next((c.num for c in result.chapters if c.id == chapter_id), num)
        await run_in_threadpool(_added, _lib(request), result, num, filename or "a file", started)
        return result
    finally:
        Path(tmp.name).unlink(missing_ok=True)  # no-op when ingest moved it

# ---- page capture: sources that serve pages, not archives ----

class KnownPagesIn(BaseModel):
    keys: list[str] = Field(default_factory=list, max_length=2000)


class CapturedImage(BaseModel):
    key: str                # the image's own name — the dedup key
    url: str = ""           # where it came from (provenance only)
    data: str               # base64 bytes, fetched in the page's own context
    contentType: str = ""


class CapturePagesIn(BaseModel):
    pageUrl: str = ""       # the reader page these images were taken from
    images: list[CapturedImage] = []


@router.post("/titles/{title_id}/chapters/{chapter_id}/pages/known", response_model=list[str])
def known_chapter_pages(request: Request, title_id: str, chapter_id: str, body: KnownPagesIn) -> list[str]:
    """Of `keys`, which this chapter ALREADY holds — the client fetches only the
    rest, so flipping back through a chapter downloads nothing twice."""
    stored = set(_lib(request).stored_page_keys(title_id, chapter_id))
    return [k for k in body.keys if k in stored]


@router.post("/titles/{title_id}/chapters/{chapter_id}/pages/capture", response_model=TitleOut)
def capture_chapter_pages(request: Request, title_id: str, chapter_id: str, body: CapturePagesIn) -> TitleOut:
    """Append page images captured from a reader page into the ARMED chapter
    row. Images whose key is already stored are skipped."""
    if len(body.images) > _MAX_PAGES_PER_CAPTURE:
        raise HTTPException(status_code=413, detail="too many images in one capture")
    images: list[tuple[bytes, str, str]] = []
    for img in body.images:
        try:
            data = base64.b64decode(img.data, validate=True)
        except (binascii.Error, ValueError):
            continue
        if not data or len(data) > _MAX_PAGE_BYTES or not img.key:
            continue
        # the BYTES decide the format: a CDN's content-type (and the name it
        # serves an image under) is routinely wrong, and a mislabelled page
        # would be unreadable in any external viewer
        ext = media.sniff_ext(data) \
            or _EXT_BY_CT.get(img.contentType.split(";")[0].strip().lower()) \
            or (Path(urlsplit(img.url or img.key).path).suffix.lstrip(".").lower())
        if f".{ext}" not in media.IMAGE_EXTS:
            continue  # not an image at all — never store it as a page
        images.append((data, f".{ext}", img.key))
    try:
        result = _lib(request).capture_chapter_pages(
            title_id, chapter_id, page_url=body.pageUrl, images=images)
    except media.UnsupportedArchiveError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    if result is None:
        raise HTTPException(status_code=404, detail="title or chapter not found")
    return result[0]


class PagesDeleteIn(BaseModel):
    indices: list[int]


class PagesMoveIn(BaseModel):
    to: str            # target chapter id (must exist; archive created on demand)
    indices: list[int]


@router.post("/titles/{title_id}/chapters/{chapter_id}/pages/add", response_model=TitleOut)
async def add_chapter_pages(
    request: Request, title_id: str, chapter_id: str, files: list[UploadFile] = File(...),
) -> TitleOut:
    """Append loose images (multi-select or a whole folder) to an entry's
    archive — created on first add. Non-image files are skipped silently, so a
    folder upload with stray junk still works."""
    payload: list[tuple[bytes, str]] = []
    for f in files:
        ext = Path(f.filename or "").suffix.lower()
        if ext not in media.IMAGE_EXTS:
            continue
        data = await f.read()
        if data:
            payload.append((data, ext))
    if not payload:
        raise HTTPException(status_code=422, detail="no image files in the upload")
    started = time.monotonic()
    try:
        # a folder import decodes and rewrites the whole archive — off the loop
        result = await run_in_threadpool(
            _lib(request).add_chapter_pages, title_id, chapter_id, payload)
    except media.UnsupportedArchiveError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    if result is None:
        raise HTTPException(status_code=404, detail="title or chapter not found")
    num = next((c.num for c in result.chapters if c.id == chapter_id), "")
    await run_in_threadpool(_added, _lib(request), result, num,
                            f"{len(payload)} image{'' if len(payload) == 1 else 's'}", started)
    return result


def _added(lib: Library, title: TitleOut, num: str, what: str, started: float) -> None:
    """Media the owner gave an entry by hand, in Activity's history."""
    into = " · ".join(x for x in (title.title, num and f"ch. {num}") if x)
    lib.history.add_job("media", "media added", f"{into}: {what}", time.monotonic() - started)


@router.post("/titles/{title_id}/chapters/{chapter_id}/pages/move", response_model=TitleOut)
def move_chapter_pages(request: Request, title_id: str, chapter_id: str, body: PagesMoveIn) -> TitleOut:
    """Move the selected pages into another entry of the SAME title."""
    try:
        result = _lib(request).move_chapter_pages(title_id, chapter_id, body.to, body.indices)
    except media.UnsupportedArchiveError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    if result is None:
        raise HTTPException(status_code=404, detail="title, source or target chapter not found")
    return result


class PagesOrderIn(BaseModel):
    order: list[int]  # a full permutation of the current page indices


@router.post("/titles/{title_id}/chapters/{chapter_id}/pages/reorder", response_model=TitleOut)
def reorder_chapter_pages(request: Request, title_id: str, chapter_id: str, body: PagesOrderIn) -> TitleOut:
    """Manually rearrange the pages of one entry (the archive is rewritten)."""
    try:
        result = _lib(request).reorder_chapter_pages(title_id, chapter_id, body.order)
    except media.UnsupportedArchiveError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    if result is None:
        raise HTTPException(status_code=404, detail="no downloaded media for that chapter")
    return result


@router.get("/titles/{title_id}/chapters/{chapter_id}/pages")
def chapter_pages(request: Request, title_id: str, chapter_id: str) -> dict:
    pages = _lib(request).chapter_pages(title_id, chapter_id)
    if pages is None:
        raise HTTPException(status_code=404, detail="no downloaded media for that chapter")
    return {"count": len(pages)}


# A player does not ask for a range it intends to read whole. Chromium asks for
# `bytes=N-` — this byte to the end of the file — reads a hundred kilobytes, drops
# the connection, and asks again a hundred kilobytes further on. Taking that ask
# literally means committing to hundreds of MB the player will abandon: a new TCP
# connection and a fresh open() on the vault disk per fragment, with every byte
# already read thrown away. A window it will read to the end costs the same bytes
# and none of the churn. Measured on a 4K episode over a network vault: 0.29x
# playback with 83 buffer fragments and 69 dropped frames, against 0.97x with 8
# fragments and none.
VIDEO_WINDOW = 8 * 1024 * 1024
# A window lasts a player this long, about: the vault's background work keeps off
# the disk from one ask to the next (library/previews.py)
PLAYING = 20.0


def _open_ended_start(range_header: str, size: int) -> int | None:
    """The first byte of a single `bytes=N-` ask, or None for anything else: an
    explicit `bytes=N-M` and a suffix `bytes=-N` are answered exactly as asked."""
    if not range_header.startswith("bytes="):
        return None
    spec = range_header[6:].strip()
    if "," in spec:
        return None
    first, sep, last = spec.partition("-")
    if not sep or last or not first.isdigit():
        return None
    start = int(first)
    return start if start < size else None


def _window(path: Path, start: int, length: int) -> Iterator[bytes]:
    with path.open("rb") as f:
        f.seek(start)
        left = length
        while left > 0:
            chunk = f.read(min(256 * 1024, left))
            if not chunk:
                return
            left -= len(chunk)
            yield chunk


@router.get("/titles/{title_id}/chapters/{chapter_id}/video")
def chapter_video(request: Request, title_id: str, chapter_id: str) -> Response:
    """The episode file the window plays — the stored one, or its playable copy
    (design/playable-copies.md) — sent as it is, never re-containered on the
    way out. An open-ended ask gets a window; anything else FileResponse answers,
    so an explicit range still comes back as a 206 and seeking works untouched."""
    _lib(request).previews.aside(PLAYING)
    path = _lib(request).chapter_video_path(title_id, chapter_id)
    if path is None:
        raise HTTPException(status_code=404, detail="no video for this chapter")
    content_type = media.VIDEO_CT_BY_EXT.get(path.suffix.lower(), "application/octet-stream")
    start = _open_ended_start(request.headers.get("range", ""), size := path.stat().st_size)
    if start is not None:
        end = min(start + VIDEO_WINDOW, size) - 1
        return StreamingResponse(
            _window(path, start, end - start + 1),
            status_code=206,
            media_type=content_type,
            headers={
                "Content-Range": f"bytes {start}-{end}/{size}",
                "Content-Length": str(end - start + 1),
                "Cache-Control": "no-store",
                "Accept-Ranges": "bytes",
            })
    return FileResponse(
        path,
        media_type=content_type,
        # An episode is streamed by range from a disk the app already owns, so
        # persisting it buys nothing and costs everything: one 600 MB file does
        # not fit a store that holds a few hundred MB in total, so it evicts
        # every cover and page preview and then churns for the rest of playback
        # — on the same disk the stream is reading through. This drops only the
        # PERSISTENCE; the player's in-memory buffer, and seeking inside it, are
        # untouched.
        headers={"Cache-Control": "no-store", "Accept-Ranges": "bytes"})


class PlaybackIn(BaseModel):
    duration: float = 0.0


# ---- an episode's subtitles (design/subtitles.md §3) ----

MAX_SUBTITLE = 20 * 1024 * 1024  # a season of dialogue is a few hundred kilobytes


@router.post("/titles/{title_id}/chapters/{chapter_id}/subtitles", response_model=TitleOut)
async def add_subtitle(
    request: Request, title_id: str, chapter_id: str, file: UploadFile = File(...),
    lang: str = Form(""), label: str = Form(""), default: bool = Form(False),
) -> TitleOut:
    data = await file.read()
    if not data or len(data) > MAX_SUBTITLE:
        raise HTTPException(status_code=422, detail="a subtitle file (srt, vtt, ass or ssa) is required")
    try:
        result = await run_in_threadpool(
            _lib(request).add_subtitle, title_id, chapter_id, data, file.filename or "",
            lang=lang, label=label, default=default or None)
    except media.UnsupportedArchiveError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    if result is None:
        raise HTTPException(status_code=404, detail="title or entry not found")
    return result


class SubtitleFromDownloadsIn(BaseModel):
    name: str
    lang: str = ""
    label: str = ""
    default: bool = False


@router.post("/titles/{title_id}/chapters/{chapter_id}/subtitles/from-downloads", response_model=TitleOut)
def subtitle_from_downloads(request: Request, title_id: str, chapter_id: str,
                            body: SubtitleFromDownloadsIn) -> TitleOut:
    try:
        result = _lib(request).subtitle_from_downloads(
            title_id, chapter_id, body.name, lang=body.lang, label=body.label, default=body.default or None)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="that file is no longer in the library's downloads")
    except media.UnsupportedArchiveError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    if result is None:
        raise HTTPException(status_code=404, detail="title or entry not found")
    return result


class SubtitlePatch(BaseModel):
    lang: str | None = None
    label: str | None = None
    default: bool | None = None


@router.patch("/titles/{title_id}/chapters/{chapter_id}/subtitles/{sub_id}", response_model=TitleOut)
def update_subtitle(request: Request, title_id: str, chapter_id: str, sub_id: str,
                    body: SubtitlePatch) -> TitleOut:
    result = _lib(request).update_subtitle(title_id, chapter_id, sub_id, lang=body.lang,
                                           label=body.label, default=body.default)
    if result is None:
        raise HTTPException(status_code=404, detail="no such subtitle")
    return result


@router.delete("/titles/{title_id}/chapters/{chapter_id}/subtitles/{sub_id}", response_model=TitleOut)
def remove_subtitle(request: Request, title_id: str, chapter_id: str, sub_id: str) -> TitleOut:
    try:
        result = _lib(request).remove_subtitle(title_id, chapter_id, sub_id)
    except media.MediaInUseError as exc:
        raise HTTPException(status_code=409, detail=f"“{exc}” is open right now — close the player and try again")
    if result is None:
        raise HTTPException(status_code=404, detail="no such subtitle")
    return result


@router.get("/titles/{title_id}/chapters/{chapter_id}/subtitles/{sub_id}")
def subtitle(request: Request, title_id: str, chapter_id: str, sub_id: str) -> FileResponse:
    """The track as WebVTT. Its URL carries the file's digest (`?v=`), so a
    replaced track is a new URL and the old one may be cached for good."""
    path = _lib(request).subtitle_file(title_id, chapter_id, sub_id)
    if path is None:
        raise HTTPException(status_code=404, detail="no such subtitle")
    return FileResponse(path, media_type="text/vtt; charset=utf-8",
                        headers={"Cache-Control": "max-age=31536000, immutable"})


@router.post("/titles/{title_id}/chapters/{chapter_id}/video/meta", response_model=TitleOut)
def chapter_video_meta(request: Request, title_id: str, chapter_id: str,
                       body: PlaybackIn) -> TitleOut:
    """What only a player can tell us: how long the episode actually is. Read
    once, on first play, and kept in the sidecar so the list can show it without
    opening the file (and without an ffprobe the app does not ship yet)."""
    title = _lib(request).set_video_duration(title_id, chapter_id, body.duration)
    if title is None:
        raise HTTPException(status_code=404, detail="chapter not found")
    return title


# ---- playable copies (design/playable-copies.md) ----

@router.get("/copies")
def list_copies(request: Request) -> dict:
    """The copies being made, waiting, or failed — Activity lists them, and a
    player waiting on one shows how far it got — plus the latest that landed,
    numbered, for a window that was not looking when they did."""
    return _lib(request).copies.state()


@router.post("/titles/{title_id}/chapters/{chapter_id}/copy")
def request_copy(request: Request, title_id: str, chapter_id: str, encode: bool = False) -> dict:
    """The window opened this episode and could not show it, or the human asked.
    `encode`: the window plays it but drops frames — the picture is made anew."""
    queue = _lib(request).copies
    if not queue.available:
        raise HTTPException(status_code=409, detail="ffmpeg is not available")
    job = queue.request(title_id, chapter_id, encode)
    if job is None:
        raise HTTPException(status_code=404, detail="no episode for this chapter")
    return {"state": "landed"} if job == "landed" else job.out()


@router.post("/copies/{job_id}/retry")
def retry_copy(request: Request, job_id: str) -> dict:
    if not _lib(request).copies.retry(job_id):
        raise HTTPException(status_code=404, detail="no failed copy with this id")
    return {"ok": True}


@router.delete("/copies/{job_id}")
def drop_copy(request: Request, job_id: str) -> dict:
    if not _lib(request).copies.drop(job_id):
        raise HTTPException(status_code=404, detail="no copy with this id")
    return {"ok": True}


@router.get("/titles/{title_id}/chapters/{chapter_id}/frames/{kind}")
def chapter_frames(request: Request, title_id: str, chapter_id: str, kind: str,
                   w: int = 0, v: str = "") -> Response:
    """A stored still for an episode — `poster` or `sheet`.

    404 until the window has cut one: an episode with no stills yet is a normal
    state, not an error."""
    _lib(request).previews.aside()
    got = _lib(request).chapter_frames(title_id, chapter_id, kind,
                                       min(max(w, 0), 1600) or None, v)
    if got is None:
        raise HTTPException(status_code=404, detail="no frames")
    data, content_type = got
    return Response(content=data, media_type=content_type, headers=_versioned(v))


@router.put("/titles/{title_id}/chapters/{chapter_id}/frames/{kind}", response_model=TitleOut)
async def put_chapter_frames(request: Request, title_id: str, chapter_id: str,
                             kind: str, grid: str = "") -> TitleOut:
    """Stills the WINDOW decoded, stored in the vault so they are decoded once."""
    data = await request.body()
    if len(data) > 8 * 1024 * 1024:
        raise HTTPException(413, "frames too large")
    lib = _lib(request)
    if not await run_in_threadpool(lib.save_chapter_frames, title_id, chapter_id, kind,
                                   data, grid[:8]):
        raise HTTPException(400, "not a JPEG, no such chapter, or unknown kind")
    out = lib.get(title_id)
    if out is None:
        raise HTTPException(404, "no such title")
    return out


@router.get("/titles/{title_id}/chapters/{chapter_id}/picture")
def entry_picture(request: Request, title_id: str, chapter_id: str, v: str = "") -> Response:
    """The one picture a chapter's card wears (library/pictures.py): made ahead,
    one small file. An episode wears its poster (`frames/poster`): none here."""
    previews = _lib(request).previews
    previews.aside()
    got = previews.picture(title_id, chapter_id, v)
    if got is None:
        raise HTTPException(status_code=404, detail="no picture")
    data, content_type = got
    return Response(content=data, media_type=content_type, headers=_versioned(v))


@router.get("/titles/{title_id}/chapters/{chapter_id}/pages/{index}")
def chapter_page(request: Request, title_id: str, chapter_id: str, index: int,
                 w: int = 0, cap: float = 0, v: str = "") -> Response:
    """A page image; `w` > 0 serves a cached downscaled JPEG preview, and
    `cap` > 0 additionally crops very tall pages to width×cap from the top."""
    _lib(request).previews.aside()
    width = min(max(w, 0), 1024) or None
    ratio = min(max(cap, 0.0), 4.0) or None
    got = _lib(request).chapter_page(title_id, chapter_id, index, width, ratio, v)
    if got is None:
        raise HTTPException(status_code=404, detail="page not found")
    data, content_type = got
    return Response(content=data, media_type=content_type, headers=_versioned(v))


def _versioned(v: str) -> dict[str, str]:
    """A URL that names its version never changes what it serves."""
    return {"Cache-Control": "max-age=31536000, immutable" if v else "max-age=86400"}


@router.post("/titles/{title_id}/chapters/{chapter_id}/pages/delete", response_model=TitleOut)
def delete_chapter_pages(request: Request, title_id: str, chapter_id: str, body: PagesDeleteIn) -> TitleOut:
    """Rewrite the archive without the given page indices (atomic)."""
    result = _lib(request).delete_chapter_pages(title_id, chapter_id, body.indices)
    if result is None:
        raise HTTPException(status_code=404, detail="no downloaded media for that chapter")
    return result


def _held(name: str) -> HTTPException:
    """Windows refuses to unlink an open file, and the holder is almost always
    the player on the very entry being deleted — so the answer says which file
    and what to do about it, instead of a 500 out of `os.unlink`."""
    return HTTPException(409, f"“{name}” is open right now — close the player or the "
                              f"reader on this entry, then delete it")


@router.delete("/titles/{title_id}/chapters/{chapter_id}/media", response_model=TitleOut)
def delete_chapter_media(request: Request, title_id: str, chapter_id: str) -> TitleOut:
    """Remove the downloaded archive; the chapter row stays."""
    try:
        result = _lib(request).delete_chapter_media(title_id, chapter_id)
    except MediaInUseError as e:
        raise _held(str(e))
    if result is None:
        raise HTTPException(status_code=404, detail="title not found")
    return result


@router.delete("/titles/{title_id}/chapters/{chapter_id}", response_model=TitleOut)
def delete_chapter_row(request: Request, title_id: str, chapter_id: str) -> TitleOut:
    """Remove the chapter row AND its downloaded media."""
    try:
        result = _lib(request).delete_chapter_row(title_id, chapter_id)
    except MediaInUseError as e:
        raise _held(str(e))
    if result is None:
        raise HTTPException(status_code=404, detail="chapter not found")
    return result


# ---- derived collections ----

@router.post("/authors/{author_id}/favorite", response_model=list[BrowseGroup])
def set_author_favorite(request: Request, author_id: str, value: bool = True) -> list[Author]:
    """Write-through: mark an author as favorite (persisted in the vault)."""
    if not _lib(request).set_author_favorite(author_id, value):
        raise HTTPException(status_code=404, detail="author not found")
    return _lib(request).browse("authors")


@router.delete("/sources/{domain}")
def delete_source(request: Request, domain: str) -> dict:
    """Remove a source from the Sources list and forget its learned recipe.
    Titles KEEP their source links — those are removed per title, explicitly.
    Capturing from the domain again (saving a recipe) brings it back."""
    lib = _lib(request)
    recipe_deleted = lib.recipes.delete(domain)  # first: it is the write that may refuse
    lib.source_prefs.set_removed(domain, True)
    return {"hidden": True, "recipeDeleted": recipe_deleted}


class SourcesRemoveIn(BaseModel):
    domains: list[str] = Field(min_length=1)


@router.post("/sources/remove", response_model=list[Source])
def remove_sources(body: SourcesRemoveIn, request: Request) -> list[Source]:
    """Several sites removed, as `DELETE /sources/{domain}` removes one."""
    lib = _lib(request)
    domains = [d for d in (x.strip() for x in body.domains) if d]
    if not domains:
        raise HTTPException(422, "no site named")
    for domain in domains:
        lib.recipes.delete(domain)
    lib.source_prefs.set_removed_many(domains, True)
    return list_sources(request)


class GroupRenameIn(BaseModel):
    name: str = Field(min_length=1)  # in the body: a group's name is free text, "/" included
    to: str = Field(min_length=1)


@router.post("/source-groups/rename", response_model=list[Source])
def rename_source_group(body: GroupRenameIn, request: Request) -> list[Source]:
    """A group renamed with every site in it, in one write."""
    if not body.to.strip():
        raise HTTPException(422, "a group needs a name")
    try:
        _lib(request).source_prefs.rename_group(body.name, body.to)
    except ValueError as e:
        raise HTTPException(409, str(e)) from e
    return list_sources(request)


class GroupNameIn(BaseModel):
    name: str = Field(min_length=1)


@router.post("/source-groups/delete", response_model=list[Source])
def delete_source_group(body: GroupNameIn, request: Request) -> list[Source]:
    """A group gone; its sites are left with no group — in one write."""
    _lib(request).source_prefs.delete_group(body.name)
    return list_sources(request)


@router.get("/browse/{field_id}", response_model=list[BrowseGroup])
def browse_by(
    field_id: str,
    request: Request,
    search: str | None = None,
    progress: str | None = None,
    fav: bool = False,
    min_rating: int | None = None,
    f: list[str] = Query(default=[]),
    nf: list[str] = Query(default=[]),
) -> list[BrowseGroup]:
    if field_id not in fields.by_id():
        raise HTTPException(404, "no such field")
    sel = _selection(search, progress, fav, min_rating, f, nf)
    narrowed = any((search, progress, fav, min_rating, f, nf))
    return _lib(request).browse(field_id, sel if narrowed else None)


@router.get("/sources", response_model=list[Source])
def list_sources(request: Request) -> list[Source]:
    lib = _lib(request)
    try:
        stored, recipes = lib.recipes.catalog()
    except UnreadableDocument:
        # the sites are still the owner's to arrange: a broken recipes.json says
        # so where recipes are used, not by taking the whole list down with it
        stored, recipes = set(), {}
    layer = lib.source_prefs.snapshot()
    sources = [s for s in lib.sources() if domain_key(s.domain) not in layer.removed]
    # A site is also a source once you have bookmarked a page on it or taught it
    # a recipe — the library derives sources from TITLES, so a domain you have
    # not captured from yet would otherwise have its bookmarks saved and never
    # shown, which reads as "the star did nothing".
    known = {domain_key(s.domain) for s in sources}
    for domain in sorted((set(layer.prefs) | stored) - known - layer.removed):
        sources.append(Source(id=safe_id(domain), domain=domain,
                              homepage=f"https://{domain}/", titles=0))
    for s in sources:  # join the saved per-domain recipe onto each source
        recipe = recipes.get(domain_key(s.domain))
        if recipe is not None:
            s.hasRecipe = True
            s.recipeVer = recipe.version
            s.fields = list(recipe.fields.keys())
        mine = layer.prefs.get(domain_key(s.domain)) or {}
        s.group = str(mine.get("group") or "")
        s.frozen = bool(mine.get("frozen"))
        s.homepage = str(mine.get("homepage") or "") or s.homepage
        s.bookmarks = [Bookmark.model_validate(b) for b in (mine.get("bookmarks") or [])
                       if isinstance(b, dict) and b.get("url")]
        s.folders = [f for f in (mine.get("folders") or []) if isinstance(f, str)]
        s.saveTo = str(mine.get("saveTo") or "")
    # In the owner's order — the list IS the order everything draws them in; a
    # site never placed comes after, the ones with the most titles first.
    at = {d: i for i, d in enumerate(layer.order)}
    sources.sort(key=lambda s: (at.get(domain_key(s.domain), len(at)), -s.titles, s.domain))
    return sources


class SourcePrefsIn(BaseModel):
    """Partial: send what changes. Bookmarks and folders arrive as the WHOLE
    list — an index into a list somebody else may have reordered is not a
    stable address."""
    group: str | None = None
    bookmarks: list[Bookmark] | None = None
    folders: list[str] | None = None
    saveTo: str | None = None
    frozen: bool | None = None
    homepage: str | None = None  # "" = the site's root again

    def change(self) -> dict:
        """What it says, as SourcePrefs takes it."""
        homepage = self.homepage.strip() if self.homepage is not None else None
        if homepage and (urlsplit(homepage).scheme not in ("http", "https") or not urlsplit(homepage).netloc):
            raise HTTPException(422, "a homepage is an http(s) address")
        return {"group": self.group, "folders": self.folders, "save_to": self.saveTo,
                "frozen": self.frozen, "homepage": homepage,
                "bookmarks": None if self.bookmarks is None
                # only what was sent: a link with no date sent is dated, one sent without one is not
                else [b.model_dump(exclude_unset=True) for b in self.bookmarks if b.url.strip()]}


@router.put("/sources/{domain}", response_model=list[Source])
def put_source_prefs(domain: str, body: SourcePrefsIn, request: Request) -> list[Source]:
    _lib(request).source_prefs.put(domain, **body.change())
    return list_sources(request)


class SourceLayerIn(BaseModel):
    """Changes to several sites — and the groups, and every site in the order
    the client now shows them — as one write."""
    sites: dict[str, SourcePrefsIn] = {}
    groups: list[str] | None = None
    order: list[str] | None = None


@router.put("/source-layer", response_model=list[Source])
def put_source_layer(body: SourceLayerIn, request: Request) -> list[Source]:
    _lib(request).source_prefs.put_layer({d: p.change() for d, p in body.sites.items()},
                                         groups=body.groups, order=body.order)
    return list_sources(request)


@router.get("/source-groups", response_model=list[str])
def list_source_groups(request: Request) -> list[str]:
    return _lib(request).source_prefs.snapshot().groups
