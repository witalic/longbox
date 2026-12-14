"""Watch's feeds (design/watch.md): each a page at a time, `cursor` the place
the page before handed out."""
from __future__ import annotations

from collections.abc import Callable
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel

from ..library import watch
from ..library.service import Library

router = APIRouter(prefix="/api/watch")

Kind = Literal["", "video", "pages", "set"]


def _lib(request: Request) -> Library:
    return request.app.state.library


def _json(body: str) -> Response:
    return Response(content=body, media_type="application/json")


def _feed(make: Callable[[], str]) -> Response:
    try:
        return _json(make())
    except watch.BadCursor:
        raise HTTPException(400, "Not a cursor this feed handed out") from None
    except watch.NoSuchTitle:
        raise HTTPException(404, "title not found") from None


@router.get("/history")
def watch_history(request: Request, cursor: str = "", kind: Kind = "") -> Response:
    """What was opened, the last first, of one kind or all."""
    return _feed(lambda: watch.history(_lib(request).index, cursor, kind))


@router.get("/home")
def watch_home(request: Request, chip: str = "", cursor: str = "") -> Response:
    """Recommendations; a chip narrows them (`continue`, `new`, `t:<type>`,
    `v:<field>:<value>`)."""
    lib = _lib(request)
    return _feed(lambda: watch.home(lib.index, lib.vault.author_favorites(), chip, cursor))


@router.get("/chips")
def watch_chips(request: Request) -> dict:
    lib = _lib(request)
    return watch.chips(lib.index, lib.vault.author_favorites())


@router.get("/following")
def watch_following(request: Request, cursor: str = "", kind: Kind = "") -> Response:
    lib = _lib(request)
    return _feed(lambda: watch.following(lib.index, lib.vault.author_favorites(), kind, cursor))


@router.get("/favourites")
def watch_favourites(request: Request, cursor: str = "", kind: Kind = "") -> Response:
    return _feed(lambda: watch.favourites(_lib(request).index, kind, cursor))


@router.get("/related")
def watch_related(request: Request, title: str, chip: str = "", cursor: str = "") -> Response:
    """Works close to `title`; a chip narrows them (`unseen`, `v:<field>:<value>`)."""
    lib = _lib(request)
    return _feed(lambda: watch.related(lib.index, lib.vault.author_favorites(), title, chip, cursor))


@router.get("/search")
def watch_search(request: Request, q: str, cursor: str = "", kind: Kind = "", unseen: bool = False,
                 recent: bool = False) -> Response:
    return _feed(lambda: watch.search(_lib(request).index, q, kind, unseen, recent, cursor))


@router.get("/suggest")
def watch_suggest(request: Request, q: str = "") -> dict:
    """What the search offers as you type — with the last searches while nothing is typed."""
    lib = _lib(request)
    out = watch.suggest(lib.index, q)
    out["recent"] = watch.WatchState(lib.vault).searches() if not q.strip() else []
    return out


class SearchedIn(BaseModel):
    q: str


@router.post("/searches")
def watch_searched(request: Request, body: SearchedIn) -> list[str]:
    """A search was run: it leads the recent ones."""
    return watch.WatchState(_lib(request).vault).searched(body.q)


@router.get("/later")
def watch_later(request: Request) -> Response:
    lib = _lib(request)
    return _json(watch.later(lib.index, watch.WatchState(lib.vault).later()))


class LaterIn(BaseModel):
    title: str
    entry: str
    put: bool = True


@router.post("/later")
def watch_put_later(request: Request, body: LaterIn) -> Response:
    """Put an entry by, or take it out."""
    lib = _lib(request)
    state = watch.WatchState(lib.vault)
    state.put_later(body.title, body.entry, body.put)
    return _json(watch.later(lib.index, state.later()))


class LaterOrderIn(BaseModel):
    order: list[tuple[str, str]]


@router.put("/later")
def watch_order_later(request: Request, body: LaterOrderIn) -> Response:
    lib = _lib(request)
    state = watch.WatchState(lib.vault)
    state.order_later(body.order)
    return _json(watch.later(lib.index, state.later()))
