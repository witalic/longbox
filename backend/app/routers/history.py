"""What Activity lists as done (design/activity.md): the downloads that ended,
the jobs that ran over the library, and the imports' reports — and clearing
them, which takes the lists only."""
from __future__ import annotations

import uuid
from typing import Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel

from ..library import history
from ..library.service import Library
from .imports import RUNS

router = APIRouter(prefix="/api/history")


def _lib(request: Request) -> Library:
    return request.app.state.library


@router.get("/downloads", response_model=list[history.Download])
def downloads(request: Request) -> list[history.Download]:
    return _lib(request).history.downloads()


@router.get("/jobs", response_model=list[history.Job])
def jobs(request: Request) -> list[history.Job]:
    return _lib(request).history.jobs()


class CaptureIn(BaseModel):
    """Pages captured off a site's reader into an entry, one sitting's worth —
    the window's to tell: it is the one that knows when one is over."""
    titleId: str
    chapterId: str
    pages: int
    pageUrl: str = ""
    seconds: float = 0


@router.post("/captures", status_code=204)
def captured(request: Request, body: CaptureIn) -> Response:
    lib = _lib(request)
    title = lib.get(body.titleId)
    row = next((c for c in title.chapters if c.id == body.chapterId), None) if title else None
    if title is None or row is None:
        raise HTTPException(status_code=404, detail="that entry is gone")
    side = lib.vault.chapter_sidecar(body.titleId, body.chapterId) or {}
    lib.history.add_download(history.Download(
        id=uuid.uuid4().hex[:12], at=history.now(), state="done", titleId=title.id, title=title.title,
        num=row.num, lang=row.lang, pageUrl=body.pageUrl,
        site=(urlsplit(body.pageUrl).hostname or "").removeprefix("www."),
        size=int(side.get("size") or 0), seconds=body.seconds, pages=body.pages))
    return Response(status_code=204)


@router.delete("/downloads/{row_id}", status_code=204)
def forget_download(request: Request, row_id: str) -> Response:
    _lib(request).history.forget_download(row_id)
    return Response(status_code=204)


@router.delete("/{kind}", status_code=204)
def clear(request: Request, kind: Literal["downloads", "imports", "jobs"], what: history.What = "all") -> Response:
    lib = _lib(request)
    if kind != "imports":
        lib.history.clear(kind, what)
        return Response(status_code=204)

    def stays(report: dict) -> bool:
        if what == "old":
            return not history.is_old(str(report.get("at", "")))
        return what == "failed" and not report.get("failed") and not report.get("stopped")

    with lib.state.edit(RUNS) as rows:
        rows[:] = [r for r in rows if isinstance(r, dict) and stays(r)]
    return Response(status_code=204)
