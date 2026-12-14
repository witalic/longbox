"""Watch (design/watch.md): feeds over the entries the index keeps a card of,
a page at a time. Every feed answers in one shape — the items (an entry's card,
why it is there, whether it stands for its whole series), the cards of the
titles they belong to, and where the next page starts ("" when there is none) —
and reads the index alone: a feed parses no document.

Recommendations are worked out here from the vault's own index — what was
rated, marked, finished and opened lately, and the people followed. Nothing
leaves the computer, and nothing is fetched (the scope rule)."""
from __future__ import annotations

import base64
import binascii
import json
import math
import secrets
import threading
from collections import Counter, OrderedDict, defaultdict, deque
from collections.abc import Callable, Iterable
from datetime import datetime, timedelta, timezone

from . import fields
from .app_docs import Records
from .index import LibraryIndex, kind_where
from .vault import Vault, safe_id

PAGE = 24
NEW_DAYS = 14          # what came in this recently is new
FADE_DAYS = 30         # what was opened lately counts for about a month
OUTSIDE_EVERY = 8      # one card in so many is from outside what you like
SAME_PERSON = 2        # …and no more than this many of eight from one person
LOOK_AHEAD = 32        # how far down the ranking a card is looked for to keep that
KEPT_RANKINGS = 16     # the rankings kept for the feeds being scrolled

# One page of a feed: (entry card JSON, its extras) — `why` (a recommendation's
# reason), `series` (the card stands for its whole series).
Item = tuple[str, dict]
# A ranking's place: (title id, entry id — "" for the title's next entry, extras;
# `whole`: the card stands for its title, which says whether it is a series).
Pick = tuple[str, str, dict]


class BadCursor(ValueError):
    """A cursor this build did not hand out."""


class NoSuchTitle(LookupError):
    """A feed was asked about a title the index does not hold."""


def _cursor(at: list) -> str:
    return base64.urlsafe_b64encode(json.dumps(at).encode()).decode()


def _after(cursor: str, shape: tuple[type, ...]) -> list | None:
    if not cursor:
        return None
    try:
        at = json.loads(base64.urlsafe_b64decode(cursor.encode()))
    except (binascii.Error, UnicodeDecodeError, ValueError) as e:
        raise BadCursor(cursor) from e
    if not (isinstance(at, list) and len(at) == len(shape)
            and all(isinstance(x, k) and not isinstance(x, bool) for x, k in zip(at, shape))):
        raise BadCursor(cursor)
    return at


def _answer(index: LibraryIndex, items: list[Item], nxt: str, extra: dict | None = None,
            titles: list[str] | None = None) -> str:
    """The page as JSON. A title gone between the entries' read and its card's
    leaves its entries without one: the window passes those by."""
    if titles is None:
        ids = list(dict.fromkeys(json.loads(card)["titleId"] for card, _ in items))
        titles = index.cards(ids=ids) if ids else []
    body = ",".join("{" + ",".join([f'"entry":{card}', *(f'"{k}":{json.dumps(v)}' for k, v in more.items())]) + "}"
                    for card, more in items)
    tail = "".join(f',"{k}":{json.dumps(v)}' for k, v in (extra or {}).items())
    return f'{{"items":[{body}],"titles":[{",".join(titles)}],"next":{json.dumps(nxt)}{tail}}}'


def _marks(n: int) -> str:
    return ",".join("?" * n)


def _like(q: str) -> str:
    """What was typed, as a LIKE pattern that matches it and only it (with ESCAPE '\\')."""
    return "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _ids(ids: Iterable[str]) -> str:
    return json.dumps(list(dict.fromkeys(ids)))


def _firsts(index: LibraryIndex, ids: Iterable[str], kind: str = "", fallback: bool = True) -> dict[str, str]:
    """Each title's next entry (of a kind): the first not read through — or,
    with `fallback`, its first when every one is."""
    ids = list(ids)
    if not ids:
        return {}
    first = "MIN(CASE WHEN read != 'read' THEN ord END)"
    narrow = f" AND {kind_where(kind)}" if kind_where(kind) else ""
    rows = index.select(
        "SELECT e.id AS id, e.card AS card FROM entry_cards_v1 e JOIN ("
        f" SELECT id, {f'COALESCE({first}, MIN(ord))' if fallback else first} AS o"
        f" FROM entry_cards_v1 WHERE id IN (SELECT value FROM json_each(?)){narrow} GROUP BY id"
        ") n ON n.id = e.id AND n.o = e.ord", [_ids(ids)])
    return {r["id"]: r["card"] for r in rows}


def _cards_of(index: LibraryIndex, keys: list[tuple[str, str]]) -> dict[tuple[str, str], str]:
    if not keys:
        return {}
    rows = index.select(
        "SELECT e.id, e.entry, e.card FROM json_each(?) j JOIN entry_cards_v1 e"
        " ON e.id = json_extract(j.value, '$[0]') AND e.entry = json_extract(j.value, '$[1]')",
        [json.dumps([list(k) for k in keys])])
    return {(r["id"], r["entry"]): r["card"] for r in rows}


# ---- rankings kept between pages ----
# A ranking — Home, Continue, Favourites, what comes next, a search — is worked
# out whole on its first page and kept under a token the cursor carries: the
# next pages are slices of the same order, so an entry opened meanwhile shifts
# nothing and the ranking is not worked out again. A token no longer kept
# (more feeds were scrolled since) works it out anew.

_kept: OrderedDict[str, list[Pick]] = OrderedDict()
_kept_lock = threading.Lock()


def _ranked(make: Callable[[], list[Pick]], cursor: str) -> tuple[list[Pick], str, int]:
    at = _after(cursor, (str, int))
    if at:
        with _kept_lock:
            got = _kept.get(at[0])
            if got is not None:
                _kept.move_to_end(at[0])
                return got, at[0], max(0, at[1])
    picks = make()
    token = secrets.token_urlsafe(9)
    with _kept_lock:
        _kept[token] = picks
        while len(_kept) > KEPT_RANKINGS:
            _kept.popitem(last=False)
    return picks, token, max(0, at[1]) if at else 0


def _page_of(index: LibraryIndex, picks: list[Pick], token: str, offset: int, limit: int, *,
             kind: str = "", fallback: bool = True, unstarted: bool = False, extra: dict | None = None) -> str:
    """One page of a kept ranking, its entries' cards read now. `unstarted`: a
    work begun since the ranking was made is passed by."""
    page = picks[offset:offset + limit]
    nxt = _cursor([token, offset + limit]) if len(picks) > offset + limit else ""
    ids = [tid for tid, _, _ in page]
    if unstarted and ids:
        begun = {r["id"] for r in index.select(
            "SELECT DISTINCT id FROM entry_cards_v1 WHERE id IN (SELECT value FROM json_each(?))"
            " AND (seen != '' OR read != 'unread')", [_ids(ids)])}
        page = [p for p in page if p[0] not in begun]
    nexts = _firsts(index, [tid for tid, entry, _ in page if not entry], kind, fallback)
    named = _cards_of(index, [(tid, entry) for tid, entry, _ in page if entry])
    whole = [tid for tid, _, more in page if more.get("whole")]
    counts = {r["id"]: r["n"] for r in index.select(
        "SELECT id, COUNT(*) AS n FROM entry_cards_v1 WHERE id IN (SELECT value FROM json_each(?)) GROUP BY id",
        [_ids(whole)])} if whole else {}
    items: list[Item] = []
    for tid, entry, more in page:
        card = named.get((tid, entry)) if entry else nexts.get(tid)
        if card is None:
            continue
        shown = {k: v for k, v in more.items() if k != "whole"}
        if more.get("whole"):
            shown["series"] = counts.get(tid, 0) > 1
        items.append((card, shown))
    return _answer(index, items, nxt, extra)


# ---- the history, and what is new: keyset feeds ----

def history(index: LibraryIndex, cursor: str = "", kind: str = "", limit: int = PAGE) -> str:
    """What was opened, the last first."""
    after = _after(cursor, (str, str, str))
    rows, titles = index.seen_entries(limit + 1, (after[0], after[1], after[2]) if after else None, kind)
    more = len(rows) > limit
    rows = rows[:limit]
    return _answer(index, [(r[3], {}) for r in rows], _cursor(list(rows[-1][:3])) if more else "",
                   titles=titles)


def _keyset(index: LibraryIndex, where: str, params: list, cursor: str, limit: int) -> str:
    """The entries `where` holds, the newest to come first — after the (added,
    title, place) the page before ended at."""
    after = _after(cursor, (str, str, int))
    rows = index.select(
        f"SELECT e.added, e.id, e.ord, e.card FROM entry_cards_v1 e WHERE {where}"
        + (" AND (e.added, e.id, e.ord) < (?, ?, ?)" if after else "")
        + " ORDER BY e.added DESC, e.id DESC, e.ord DESC LIMIT ?", [*params, *(after or []), limit + 1])
    more = len(rows) > limit
    rows = rows[:limit]
    return _answer(index, [(r["card"], {}) for r in rows],
                   _cursor([rows[-1]["added"], rows[-1]["id"], rows[-1]["ord"]]) if more else "")


def _new_since() -> str:
    return (datetime.now(timezone.utc) - timedelta(days=NEW_DAYS)).isoformat(timespec="seconds")


def _new(index: LibraryIndex, cursor: str, limit: int) -> str:
    return _keyset(index, "e.seen = '' AND e.added >= ?", [_new_since()], cursor, limit)


def following(index: LibraryIndex, followed: set[str], kind: str = "", cursor: str = "", limit: int = PAGE) -> str:
    """What came from the people you follow and your favourite works, the
    newest first."""
    names = [r["value"] for r in index.select("SELECT DISTINCT value FROM title_values_v1 WHERE field = 'authors'")
             if safe_id(r["value"]) in followed]
    where = ("(e.id IN (SELECT id FROM title_values_v1 WHERE field = 'authors'"
             " AND value IN (SELECT value FROM json_each(?))) OR e.id IN (SELECT id FROM titles WHERE fav = 1))")
    if kind_where(kind, "e"):
        where += f" AND {kind_where(kind, 'e')}"
    return _keyset(index, where, [json.dumps(names)], cursor, limit)


# ---- what the vault holds, as a ranking sees it ----

def _taste_fields() -> list[str]:
    """The fields a liking is for: who made it and what it is about — every list
    field but the computed ones."""
    return [f.id for f in fields.filterable() if f.type == "list" and f.id not in ("flags", "language")]


def _kind_of(field: str) -> str:
    """A field's values, said one at a time: "tag", "genre", "studio"."""
    f = fields.by_id().get(field)
    label = (f.label if f else field).lower()
    return label[:-1] if label.endswith("s") and not label.endswith("ss") else label


class _Vault:
    """The index read once for a ranking: each title's marks and entries, its
    people in their order, and the values it holds."""

    def __init__(self, index: LibraryIndex, followed: set[str]) -> None:
        self.index = index
        rows = index.select(
            "SELECT t.id, t.type, t.rating, t.fav, t.started, t.finished, t.touched,"
            " json_extract(c.card, '$.authors') AS authors,"
            " MAX(e.seen) AS seen, MAX(e.added) AS added, COUNT(e.entry) AS n"
            " FROM titles t JOIN entry_cards_v1 e ON e.id = t.id JOIN title_cards_v1 c ON c.id = t.id GROUP BY t.id")
        self.titles = {r["id"]: r for r in rows}
        self.authors: dict[str, list[str]] = {}
        for r in rows:
            try:
                people = json.loads(r["authors"] or "[]")
            except ValueError:
                people = []
            self.authors[r["id"]] = [p for p in people if isinstance(p, str)]
        taste = _taste_fields()
        self.values: dict[str, set[tuple[str, str]]] = defaultdict(set)
        for r in index.select(f"SELECT id, field, value FROM title_values_v1 WHERE field IN ({_marks(len(taste))})",
                              taste):
            if r["id"] in self.titles:
                self.values[r["id"]].add((r["field"], r["value"]))
        self.followed = {(f, v) for vals in self.values.values() for f, v in vals
                         if f == "authors" and safe_id(v) in followed}
        df: dict[tuple[str, str], int] = defaultdict(int)
        for vals in self.values.values():
            for fv in vals:
                df[fv] += 1
        n = len(self.titles) or 1
        self.idf = {fv: math.log((n + 1) / (k + 1)) + 1 for fv, k in df.items()}  # a rare value says more
        self.new_since = _new_since()
        self.weight = self._weights(datetime.now(timezone.utc))

    def _weights(self, now: datetime) -> dict[tuple[str, str], float]:
        """What you like: a weight on every value, from the titles that hold it.
        A work rated below three counts against what it holds, however far it
        was read."""
        weight: dict[tuple[str, str], float] = defaultdict(float)
        for tid, r in self.titles.items():
            if 0 < r["rating"] < 3:
                signal = 2.0 * (r["rating"] - 3)
            else:
                signal = (r["rating"] - 3 if r["rating"] else 0) + 2 * r["fav"] + r["finished"]
                if r["seen"]:
                    try:
                        days = (now - datetime.fromisoformat(r["seen"])).total_seconds() / 86400
                    except (ValueError, TypeError):  # a stamp written by hand, or without its zone
                        days = FADE_DAYS * 4
                    signal += 1.5 * 0.5 ** (max(0.0, days) / FADE_DAYS)
            if signal:
                for fv in self.values.get(tid, ()):
                    weight[fv] += signal
        for fv in self.followed:
            weight[fv] += 3
        return weight

    def started(self, tid: str) -> bool:
        r = self.titles[tid]
        return bool(r["started"] or r["seen"])

    def score(self, tid: str) -> tuple[float, tuple[str, str] | None]:
        """A work's worth to you, and the value that lifted it most."""
        vals = self.values.get(tid, set())
        parts = {fv: self.weight.get(fv, 0.0) * self.idf.get(fv, 1.0) for fv in vals}
        total = sum(parts.values()) / math.sqrt(len(vals) or 1)
        top = max(parts, key=lambda fv: (parts[fv], fv[0] == "authors", fv), default=None)
        if top is not None and parts[top] <= 0:
            top = None
        if (self.titles[tid]["added"] or "") >= self.new_since:
            total += 1.0
        return total, top

    def why(self, tid: str, top: tuple[str, str] | None) -> str:
        if top is None:
            return "New in the vault" if (self.titles[tid]["added"] or "") >= self.new_since \
                else "Something you have not tried"
        field, value = top
        if field == "authors":
            return f"By {value}, whom you follow" if top in self.followed else f"By {value}, whose work you like"
        kind = _kind_of(field)
        return f"{value}, {'an' if kind[:1] in 'aeiou' else 'a'} {kind} you like"


def _varied(liked: list[tuple[str, tuple | None]], outside: list[tuple[str, tuple | None]],
            v: _Vault) -> list[tuple[str, tuple | None]]:
    """The ranking kept various: no more than two of eight cards from one
    person — each of a work's people counts — and one in eight from outside
    what you like, the newest first, so the feed is not a mirror. A card that
    keeps the rule is looked for a little way down the ranking; when none
    does, the one whose people are the least shown goes."""
    out: list[tuple[str, tuple | None]] = []
    window: deque[tuple[str, ...]] = deque()
    shown: Counter[str] = Counter()

    def take(tid: str, top: tuple | None) -> None:
        people = tuple(v.authors.get(tid, ()))
        if len(window) == OUTSIDE_EVERY - 1:
            shown.subtract(window.popleft())
        window.append(people)
        shown.update(people)
        out.append((tid, top))

    rest = deque(outside)
    taken = [False] * len(liked)
    head, left = 0, len(liked)
    while left or rest:
        if rest and (not left or (len(out) + 1) % OUTSIDE_EVERY == 0):
            take(*rest.popleft())
            continue
        while taken[head]:
            head += 1
        best, load, i, looked = -1, 0, head, 0
        while i < len(liked) and looked < LOOK_AHEAD:
            if not taken[i]:
                most = max((shown[p] for p in v.authors.get(liked[i][0], ())), default=0)
                if most < SAME_PERSON:
                    best = i
                    break
                if best < 0 or most < load:
                    best, load = i, most
                looked += 1
            i += 1
        taken[best] = True
        left -= 1
        take(*liked[best])
    return out


def _order(v: _Vault, pool: list[str]) -> list[tuple[str, tuple | None]]:
    """Works by what they are worth to you, kept various. With nothing yet to
    go on, the newest of each kind in turns; what counts against you comes last."""
    scored = sorted(((tid, *v.score(tid)) for tid in pool), key=lambda r: (-r[1], r[0]))
    liked = [(tid, top) for tid, _, top in scored if top is not None]
    outside = sorted(((tid, None) for tid, s, top in scored if top is None and s >= 0),
                     key=lambda r: (v.titles[r[0]]["added"] or "", r[0]), reverse=True)
    against = [(tid, None) for tid, s, top in scored if top is None and s < 0]
    if not liked:
        by_type: dict[str, deque] = defaultdict(deque)
        for r in outside:
            by_type[v.titles[r[0]]["type"]].append(r)
        queues = list(by_type.values())
        outside = []
        while any(queues):
            outside += [q.popleft() for q in queues if q]
    return _varied(liked, outside, v) + against


# ---- Home: recommendations, and the chips over them ----

def home(index: LibraryIndex, followed: set[str], chip: str = "", cursor: str = "", limit: int = PAGE) -> str:
    """Recommendations: works you have not started, each by its first entry and
    why it is offered. The chips: `continue` (what you are in, by its next
    entry), `new` (what came lately), a kind (`t:<type>`), a value
    (`v:<field>:<value>`)."""
    if chip == "new":
        return _new(index, cursor, limit)
    if chip == "continue":
        def going() -> list[Pick]:
            v = _Vault(index, followed)
            ids = sorted((tid for tid in v.titles if v.started(tid) and not v.titles[tid]["finished"]),
                         key=lambda tid: (v.titles[tid]["seen"] or "", tid), reverse=True)
            return [(tid, "", {}) for tid in ids]
        picks, token, offset = _ranked(going, cursor)
        return _page_of(index, picks, token, offset, limit, fallback=False)

    def offered() -> list[Pick]:
        v = _Vault(index, followed)
        pool = [tid for tid in v.titles if not v.started(tid)]
        if chip.startswith("t:"):
            pool = [tid for tid in pool if v.titles[tid]["type"] == chip[2:]]
        elif chip.startswith("v:"):
            field, _, value = chip[2:].partition(":")
            pool = [tid for tid in pool if (field, value) in v.values.get(tid, set())]
        return [(tid, "", {"why": v.why(tid, top), "whole": True}) for tid, top in _order(v, pool)]
    picks, token, offset = _ranked(offered, cursor)
    return _page_of(index, picks, token, offset, limit, unstarted=True)


def chips(index: LibraryIndex, followed: set[str], many: int = 8) -> dict:
    """What Home's chips offer: the kinds of work the vault holds, and the values
    that weigh most in what you like."""
    v = _Vault(index, followed)
    types: Counter[str] = Counter(r["type"] for r in v.titles.values() if r["type"])
    liked = sorted(((fv, w * v.idf.get(fv, 1.0)) for fv, w in v.weight.items() if w > 0), key=lambda x: (-x[1], x[0]))
    return {"types": [{"v": t, "n": n} for t, n in sorted(types.items(), key=lambda x: (-x[1], x[0]))],
            "values": [{"field": f, "value": val} for (f, val), _ in liked[:many]]}


def favourites(index: LibraryIndex, kind: str = "", cursor: str = "", limit: int = PAGE) -> str:
    """The works marked ♥, each by its next entry of the kind asked — the last
    changed first."""
    narrow = f" AND {kind_where(kind, 'e')}" if kind_where(kind, "e") else ""

    def marked() -> list[Pick]:
        rows = index.select("SELECT t.id FROM titles t WHERE t.fav = 1 AND EXISTS (SELECT 1 FROM entry_cards_v1 e"
                            f" WHERE e.id = t.id{narrow}) ORDER BY t.touched DESC, t.id")
        return [(r["id"], "", {"whole": True}) for r in rows]
    picks, token, offset = _ranked(marked, cursor)
    return _page_of(index, picks, token, offset, limit, kind=kind)


# ---- what comes next, beside the stage ----

def related(index: LibraryIndex, followed: set[str], title_id: str, chip: str = "", cursor: str = "",
            limit: int = PAGE) -> str:
    """Works close to this one — by what they share, the rarer the closer, then
    by what you like — each by its next entry. The chips: `unseen`, a value
    (`v:<field>:<value>`)."""
    def close() -> list[Pick]:
        v = _Vault(index, followed)
        if title_id not in v.titles:
            raise NoSuchTitle(title_id)
        mine = v.values.get(title_id, set())
        field, _, value = chip[2:].partition(":") if chip.startswith("v:") else ("", "", "")
        scored = []
        for tid in v.titles:
            vals = v.values.get(tid, set())
            if tid == title_id or (chip == "unseen" and v.started(tid)) or (field and (field, value) not in vals):
                continue
            shared = mine & vals
            near = sum(v.idf.get(fv, 1.0) for fv in shared)
            top = max(shared, key=lambda fv: (v.idf.get(fv, 1.0), fv[0] == "authors", fv), default=None)
            scored.append((tid, near + 0.3 * v.score(tid)[0], top))
        scored.sort(key=lambda r: (-r[1], r[0]))
        return [(tid, "", {"why": (f"Also by {top[1]}" if top[0] == "authors" else f"Shares {top[1]}") if top else "",
                           "whole": True}) for tid, _, top in scored]
    picks, token, offset = _ranked(close, cursor)
    return _page_of(index, picks, token, offset, limit)


# ---- the search ----

def suggest(index: LibraryIndex, q: str, values: int = 4, series: int = 3) -> dict:
    """What the search offers as you type: the values and the works whose names
    hold what was typed, the most used first."""
    q = q.strip()
    if not q:
        return {"values": [], "series": []}
    like, taste = _like(q), _taste_fields()
    vals = index.select(
        f"SELECT field, value, COUNT(*) AS n FROM title_values_v1 WHERE field IN ({_marks(len(taste))})"
        " AND value LIKE ? ESCAPE '\\' GROUP BY field, value ORDER BY n DESC, value LIMIT ?", [*taste, like, values])
    works = index.select(
        "SELECT t.id, t.title, t.type FROM titles t WHERE t.title LIKE ? ESCAPE '\\' AND EXISTS"
        " (SELECT 1 FROM entry_cards_v1 e WHERE e.id = t.id) ORDER BY t.touched DESC LIMIT ?", [like, series])
    return {"values": [{"field": r["field"], "value": r["value"], "n": r["n"]} for r in vals],
            "series": [{"id": r["id"], "title": r["title"], "type": r["type"]} for r in works]}


def search(index: LibraryIndex, q: str, kind: str = "", unseen: bool = False, recent: bool = False,
           cursor: str = "", limit: int = PAGE) -> str:
    """Entries by their own name, their work's names and its people: a work
    found by its name or people by its next entry of what was asked, an entry
    named so by itself — the work's name first, its people next, entries
    last (or the newest first, `recent`). The value whose name matches best
    leads the first page."""
    q = q.strip()
    if not q:
        return _answer(index, [], "")
    narrow = (f" AND {kind_where(kind, 'e')}" if kind_where(kind, "e") else "") + (" AND e.seen = ''" if unseen else "")

    def found() -> list[Pick]:
        like, esc = _like(q), " ESCAPE '\\'"
        rows = index.select(
            f"SELECT e.id, e.entry, e.read, e.added, json_extract(e.card, '$.title') LIKE ?{esc} AS own,"
            f" CASE WHEN t.title LIKE ?{esc} THEN 0 WHEN t.title LIKE ?{esc} THEN 1"
            f" WHEN t.people LIKE ?{esc} THEN 2 ELSE 3 END AS how"
            " FROM entry_cards_v1 e JOIN titles t ON t.id = e.id"
            f" WHERE (t.title LIKE ?{esc} OR t.people LIKE ?{esc} OR json_extract(e.card, '$.title') LIKE ?{esc})"
            + narrow + " ORDER BY e.id, e.ord", [like, like[1:], like, like, like, like, like])
        works: dict[str, list] = defaultdict(list)
        for r in rows:
            works[r["id"]].append(r)
        hits: list[tuple[int, str, Pick]] = []
        for tid, rs in works.items():
            if rs[0]["how"] < 3:
                r = next((r for r in rs if r["read"] != "read"), rs[0])
                hits.append((rs[0]["how"], max(x["added"] for x in rs), (tid, r["entry"], {"whole": True})))
            else:
                hits += [(3, r["added"], (tid, r["entry"], {})) for r in rs if r["own"]]
        hits.sort(key=lambda x: x[1], reverse=True)  # the newest first…
        if not recent:
            hits.sort(key=lambda x: x[0])  # …within how it matched
        return [pick for _, _, pick in hits]
    picks, token, offset = _ranked(found, cursor)
    extra = {}
    if not offset and not kind and not unseen:
        top = suggest(index, q, values=1, series=0)["values"]
        extra["value"] = top[0] if top else None
    return _page_of(index, picks, token, offset, limit, extra=extra)


# ---- what Watch keeps of its own: Later, the searches ----

WATCH_DOC = "watch.json"
WATCH_SCHEMA = 1
RECENT_SEARCHES = 8


class WatchState(Records):
    """`watch.json`: what was put by for later, in its order, and the last
    searches — each list under its own key."""

    def __init__(self, vault: Vault) -> None:
        super().__init__(vault, WATCH_DOC, WATCH_SCHEMA)

    def later(self) -> list[tuple[str, str]]:
        return [(r["title"], r["entry"]) for r in self.rows("later")
                if isinstance(r, dict) and isinstance(r.get("title"), str) and isinstance(r.get("entry"), str)]

    def put_later(self, title_id: str, entry_id: str, put: bool) -> None:
        with self.edit("later") as rows:
            rows[:] = [r for r in rows if not (isinstance(r, dict) and (r.get("title"), r.get("entry"))
                                                == (title_id, entry_id))]
            if put:
                rows.append({"title": title_id, "entry": entry_id})

    def order_later(self, order: list[tuple[str, str]]) -> None:
        """Later in the order given; what it leaves out keeps its place after."""
        with self.edit("later") as rows:
            held = [(r.get("title"), r.get("entry")) for r in rows if isinstance(r, dict)]
            ordered = [k for k in order if k in held] + [k for k in held if k not in order]
            rows[:] = [{"title": t, "entry": e} for t, e in dict.fromkeys(ordered)]

    def searches(self) -> list[str]:
        return [q for q in self.rows("searches") if isinstance(q, str)]

    def searched(self, q: str) -> list[str]:
        q = q.strip()
        if not q:
            return self.searches()
        with self.edit("searches") as rows:
            rows[:] = [q, *(r for r in rows if isinstance(r, str) and r.casefold() != q.casefold())]
            del rows[RECENT_SEARCHES:]
            return list(rows)


def later(index: LibraryIndex, put_by: list[tuple[str, str]]) -> str:
    """What was put by, in the order it was — an entry since gone is left out."""
    held = _cards_of(index, put_by)
    return _answer(index, [(held[k], {}) for k in put_by if k in held], "")
