"""Watch's feeds (design/watch.md)."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response

from ..library import watch
from ..library.service import Library

router = APIRouter(prefix="/api/watch")


def _lib(request: Request) -> Library:
    return request.app.state.library


@router.get("/history")
def watch_history(request: Request, cursor: str = "",
                  kind: Literal["", "video", "pages", "set"] = "") -> Response:
    """A page of what was opened, the last first, of one kind or all."""
    try:
        body = watch.history(_lib(request).index, cursor, kind)
    except watch.BadCursor:
        raise HTTPException(400, "Not a cursor this feed handed out") from None
    return Response(content=body, media_type="application/json")
