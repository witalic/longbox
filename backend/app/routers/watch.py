"""Watch's feeds (design/watch.md): each a page at a time, `cursor` the place
the page before handed out."""
from __future__ import annotations

from collections.abc import Callable
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel

from ..library import watch
from ..library.service import Library
from .library import _selection

router = APIRouter(prefix="/api/watch")

Kind = Literal["", "video", "pages", "set"]


def _lib(request: Request) -> Library:
    return request.app.state.library


def _only(request: Request, search: str | None, progress: str | None, fav: bool, min_rating: int | None,
          f: list[str], nf: list[str]) -> set[str] | None:
    """The titles the library's filters hold, as the library is asked for them."""
    return _lib(request).index.selected(**_selection(search, progress, fav, min_rating, f, nf))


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
def watch_home(request: Request, chip: str = "", cursor: str = "", search: str | None = None,
               progress: str | None = None, fav: bool = False, min_rating: int | None = None,
               f: list[str] = Query(default=[]), nf: list[str] = Query(default=[])) -> Response:
    """Recommendations; a chip narrows them (`continue`, `new`, `t:<type>`,
    `v:<field>:<value>`), and the library's filters (`f`, `nf`, …) to the titles they hold."""
    lib = _lib(request)
    return _feed(lambda: watch.home(lib.index, lib.vault.author_favorites(), chip, cursor,
                                    only=lambda: _only(request, search, progress, fav, min_rating, f, nf)))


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
def watch_related(request: Request, title: str, entry: str = "", chip: str = "", cursor: str = "",
                  search: str | None = None, progress: str | None = None, fav: bool = False,
                  min_rating: int | None = None, f: list[str] = Query(default=[]),
                  nf: list[str] = Query(default=[]), same_type: bool = False) -> Response:
    """What comes next beside `entry` of `title`; a chip narrows it (`unseen`,
    `v:<field>:<value>`), the library's filters to the titles they hold, and
    `same_type` to the works of this one's type."""
    lib = _lib(request)
    return _feed(lambda: watch.related(lib.index, lib.vault.author_favorites(), title, chip, cursor, entry_id=entry, same_type=same_type,
                                       only=lambda: _only(request, search, progress, fav, min_rating, f, nf)))


@router.get("/maker")
def watch_maker(request: Request, title: str, entry: str = "") -> Response:
    """What the author of `title`, or its studio, made — the other list beside the stage."""
    return _feed(lambda: watch.by_maker(_lib(request).index, title, entry))


@router.get("/value")
def watch_value(request: Request, field: str, value: str, cursor: str = "", kind: Kind = "") -> Response:
    """A value's page: the entries of the works that hold it, the newest first."""
    return _feed(lambda: watch.value(_lib(request).index, field, value, kind, cursor))


@router.get("/search")
def watch_search(request: Request, q: str, cursor: str = "", kind: Kind = "", unseen: bool = False,
                 recent: bool = False, progress: str | None = None, fav: bool = False, min_rating: int | None = None,
                 f: list[str] = Query(default=[]), nf: list[str] = Query(default=[])) -> Response:
    """The entries `q` finds, among the titles the library's filters hold."""
    return _feed(lambda: watch.search(_lib(request).index, q, kind, unseen, recent, cursor,
                                      only=lambda: _only(request, None, progress, fav, min_rating, f, nf)))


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
