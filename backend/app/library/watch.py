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
import itertools
import math
import random
import secrets
import sqlite3
import threading
import weakref
from collections import Counter, OrderedDict, defaultdict, deque
from collections.abc import Callable, Iterable, Iterator, Mapping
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
PASSED_BY = 1.2        # how far a work offered (on Home, beside the stage) and passed by sinks, each time
PASSED_MOST = 3        # …and no further: what is close, or of the same kind, still comes first
PASSED_HALF_DAYS = 3   # …fading by half in so many days
PASSED_FORGOT = 14     # …and let go after so many days without an offer
KEPT_RANKINGS = {"home": 4, "other": 12}  # the rankings kept for the feeds being scrolled, by pool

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
    entries = [json.loads(card) for card, _ in items]
    keys = [(e["titleId"], e["id"]) for e in entries]
    if titles is None:
        ids = list(dict.fromkeys(tid for tid, _ in keys))
        titles = index.cards(ids=ids) if ids else []
    tiny = _tinies(index, entries)
    body = ",".join("{" + ",".join([f'"entry":{card}', *(f'"{k}":{json.dumps(v)}' for k, v in
                                                         {**more, **tiny.get(key, {})}.items())]) + "}"
                    for key, (card, more) in zip(keys, items))
    tail = "".join(f',"{k}":{json.dumps(v)}' for k, v in (extra or {}).items())
    return f'{{"items":[{body}],"titles":[{",".join(titles)}],"next":{json.dumps(nxt)}{tail}}}'


def _tinies(index: LibraryIndex, entries: list[dict]) -> dict[tuple[str, str], dict]:
    """The tiny pictures the index holds of these entries, as they are now
    (library/pictures.py): a card has something to show before its file is read."""
    if not entries:
        return {}
    rows = index.select("SELECT l.id, l.entry, l.tiny FROM json_each(?) j JOIN entry_looks_v1 l"
                        " ON l.id = json_extract(j.value, '$[0]') AND l.entry = json_extract(j.value, '$[1]')"
                        " WHERE l.tiny != x'' AND l.v IN (json_extract(j.value, '$[2]'), json_extract(j.value, '$[3]'))",
                        [json.dumps([[e["titleId"], e["id"], e["v"], e["stills"]] for e in entries])])
    return {(r["id"], r["entry"]): {"tiny": base64.b64encode(r["tiny"]).decode()} for r in rows}


def _marks(n: int) -> str:
    return ",".join("?" * n)


def _like(q: str) -> str:
    """What was typed, as a LIKE pattern that matches it and only it (with ESCAPE '\\')."""
    return "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _ids(ids: Iterable[str]) -> str:
    return json.dumps(list(dict.fromkeys(ids)))


# A label — chapter 12, episode 3 — may come in several translations: they are
# one card, in the language last opened in its work, and a label read in one
# is read. An entry without a label is a label of its own.

def _label(r: Mapping[str, str]) -> str:
    return r["num"] or f"\0{r['entry']}"


def _labels(rows: Iterable) -> list[dict]:
    """One row a label, in each work's order: the translation in the language
    last opened there (else the first), seen or read when any of them is."""
    by_title: dict[str, list] = defaultdict(list)
    for r in rows:
        by_title[r["id"]].append(r)
    out: list[dict] = []
    for tid, rs in by_title.items():
        rs.sort(key=lambda r: r["ord"])
        last = max((r for r in rs if r["seen"]), key=lambda r: r["seen"], default=None)
        lang = last["lang"] if last else None
        labels: dict[str, list] = {}
        for r in rs:
            labels.setdefault(_label(r), []).append(r)
        for ts in labels.values():
            pick = next((r for r in ts if r["lang"] == lang), ts[0])
            out.append({**dict(pick), "added": max(r["added"] or "" for r in ts),
                        "seen": max(r["seen"] or "" for r in ts), "done": any(r["read"] == "read" for r in ts)})
    return out


_LABELLED = "e.id, e.entry, e.ord, e.num, e.lang, e.kind, e.added, e.seen, e.read"


def _firsts(index: LibraryIndex, ids: Iterable[str], kind: str = "", fallback: bool = True) -> dict[str, str]:
    """Each title's next entry (of a kind): the first label not read through, in
    the language last opened there — or, with `fallback`, its first when every
    one is."""
    ids = list(ids)
    if not ids:
        return {}
    narrow = f" AND {kind_where(kind, 'e')}" if kind_where(kind, "e") else ""
    rows = index.select(f"SELECT {_LABELLED} FROM entry_cards_v2 e WHERE e.id IN (SELECT value FROM json_each(?))"
                        + narrow, [_ids(ids)])
    picked: dict[str, tuple[str, str]] = {}
    for r in _labels(rows):  # in each work's order
        if r["id"] in picked and picked[r["id"]][1]:
            continue
        if not r["done"]:
            picked[r["id"]] = (r["entry"], "next")
        elif fallback and r["id"] not in picked:
            picked[r["id"]] = (r["entry"], "")
    cards = _cards_of(index, [(tid, entry) for tid, (entry, _) in picked.items()])
    return {tid: cards[(tid, entry)] for tid, (entry, _) in picked.items() if (tid, entry) in cards}


def _cards_of(index: LibraryIndex, keys: list[tuple[str, str]]) -> dict[tuple[str, str], str]:
    if not keys:
        return {}
    rows = index.select(
        "SELECT e.id, e.entry, e.card FROM json_each(?) j JOIN entry_cards_v2 e"
        " ON e.id = json_extract(j.value, '$[0]') AND e.entry = json_extract(j.value, '$[1]')",
        [json.dumps([list(k) for k in keys])])
    return {(r["id"], r["entry"]): r["card"] for r in rows}


# ---- rankings kept between pages ----
# A ranking — Home, Continue, Favourites, what comes next, a search — is kept
# under a token the cursor carries: the next pages are slices of the same
# order, so an entry opened meanwhile shifts nothing and nothing is worked out
# again. It is worked out only as far as it is scrolled: a vault of a hundred
# thousand entries is ranked a page or two at a time. A token no longer kept
# (more feeds were scrolled since) starts it anew.

class _Kept:
    """A ranking as far as it was worked out, and the way on."""

    def __init__(self, picks: Iterable[Pick]) -> None:
        self.done: list[Pick] = []
        self.rest = iter(picks)
        self.lock = threading.Lock()

    def upto(self, n: int) -> list[Pick]:
        with self.lock:
            while len(self.done) < n:
                nxt = next(self.rest, None)
                if nxt is None:
                    break
                self.done.append(nxt)
            return self.done[:n]


# Home's own pool: what comes next beside every entry opened would otherwise
# push the Home being scrolled out, and a Home drawn anew is another order.
_kept: dict[str, OrderedDict[str, _Kept]] = {pool: OrderedDict() for pool in KEPT_RANKINGS}
_kept_lock = threading.Lock()


def _ranked(make: Callable[[], Iterable[Pick]], cursor: str, pool: str = "other") -> tuple[_Kept, str, int]:
    """A ranking kept under its cursor's token — `make` builds the picks, and
    what it read to rank them is let go before the first is taken: a kept
    ranking holds its order, not the index it was worked out from."""
    at = _after(cursor, (str, int))
    kept_here = _kept[pool]
    if at:
        with _kept_lock:
            got = kept_here.get(at[0])
            if got is not None:
                kept_here.move_to_end(at[0])
                return got, at[0], max(0, at[1])
    kept = _Kept(make())
    token = secrets.token_urlsafe(9)
    with _kept_lock:
        kept_here[token] = kept
        while len(kept_here) > KEPT_RANKINGS[pool]:
            kept_here.popitem(last=False)
    return kept, token, max(0, at[1]) if at else 0


def _page_of(index: LibraryIndex, kept: _Kept, token: str, offset: int, limit: int, *,
             kind: str = "", fallback: bool = True, unseen: bool = False, extra: dict | None = None,
             took: Callable[[list[str]], None] | None = None) -> str:
    """One page of a kept ranking, its entries' cards read now. `unseen`: an
    entry opened since the ranking was made is passed by. `took`: told the
    works the page offers."""
    got = kept.upto(offset + limit + 1)
    page = got[offset:offset + limit]
    nxt = _cursor([token, offset + limit]) if len(got) > offset + limit else ""
    if unseen and page:  # a label opened in any of its translations
        opened = {(r["id"], r["entry"]) for r in index.select(
            "SELECT e.id, e.entry FROM json_each(?) j JOIN entry_cards_v2 e"
            " ON e.id = json_extract(j.value, '$[0]') AND e.entry = json_extract(j.value, '$[1]')"
            " WHERE EXISTS (SELECT 1 FROM entry_cards_v2 x WHERE x.id = e.id"
            " AND (x.entry = e.entry OR (e.num != '' AND x.num = e.num)) AND (x.seen != '' OR x.read = 'read'))",
            [json.dumps([[t, e] for t, e, _ in page if e])])}
        page = [p for p in page if (p[0], p[1]) not in opened]
    nexts = _firsts(index, [tid for tid, entry, _ in page if not entry], kind, fallback)
    named = _cards_of(index, [(tid, entry) for tid, entry, _ in page if entry])
    whole = [tid for tid, _, more in page if more.get("whole")]
    counts = {r["id"]: r["n"] for r in index.select(
        "SELECT id, COUNT(*) AS n FROM entry_cards_v2 WHERE id IN (SELECT value FROM json_each(?)) GROUP BY id",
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
    if took and items:
        took([tid for tid, _, _ in page])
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


def _keyset(index: LibraryIndex, where: str, params: list, cursor: str, limit: int, extra: dict | None = None) -> str:
    """The entries `where` holds, the newest to come first — after the (added,
    title, place) the page before ended at."""
    after = _after(cursor, (str, str, int))
    rows = index.select(
        f"SELECT e.added, e.id, e.ord, e.card FROM entry_cards_v2 e WHERE {where}"
        + (" AND (e.added, e.id, e.ord) < (?, ?, ?)" if after else "")
        + " ORDER BY e.added DESC, e.id DESC, e.ord DESC LIMIT ?", [*params, *(after or []), limit + 1])
    more = len(rows) > limit
    rows = rows[:limit]
    return _answer(index, [(r["card"], {}) for r in rows],
                   _cursor([rows[-1]["added"], rows[-1]["id"], rows[-1]["ord"]]) if more else "", extra)


def _new_since() -> str:
    return (datetime.now(timezone.utc) - timedelta(days=NEW_DAYS)).isoformat(timespec="seconds")


# a label's first translation stands for it in a feed by when things came
_FIRST_OF_LABEL = (" AND (e.num = '' OR NOT EXISTS (SELECT 1 FROM entry_cards_v2 x"
                   " WHERE x.id = e.id AND x.num = e.num AND x.ord < e.ord))")
# …and a label is not seen while none of its translations is
_LABEL_UNSEEN = (" AND e.seen = '' AND (e.num = '' OR NOT EXISTS (SELECT 1 FROM entry_cards_v2 x"
                 " WHERE x.id = e.id AND x.num = e.num AND x.seen != ''))")


def _within(only: set[str] | None) -> tuple[str, list]:
    """The entries (as `e`) of the titles a selection holds."""
    return ("", []) if only is None else (" AND e.id IN (SELECT value FROM json_each(?))", [_ids(only)])


def _new(index: LibraryIndex, cursor: str, limit: int, only: set[str] | None = None) -> str:
    within, params = _within(only)
    return _keyset(index, "e.added >= ?" + _LABEL_UNSEEN + _FIRST_OF_LABEL + within, [_new_since(), *params],
                   cursor, limit)


def following(index: LibraryIndex, followed: set[str], kind: str = "", cursor: str = "", limit: int = PAGE) -> str:
    """What came from the people you follow and your favourite works, the
    newest first."""
    names = [r["value"] for r in index.select("SELECT DISTINCT value FROM title_values_v1 WHERE field = 'authors'")
             if safe_id(r["value"]) in followed]
    where = ("(e.id IN (SELECT id FROM title_values_v1 WHERE field = 'authors'"
             " AND value IN (SELECT value FROM json_each(?))) OR e.id IN (SELECT id FROM titles WHERE fav = 1))")
    if kind_where(kind, "e"):
        where += f" AND {kind_where(kind, 'e')}"
    return _keyset(index, where + _FIRST_OF_LABEL, [json.dumps(names)], cursor, limit)


def value(index: LibraryIndex, field: str, value_: str, kind: str = "", cursor: str = "", limit: int = PAGE) -> str:
    """A value's page (an author, a tag, a studio): the episodes and chapters
    of the works that hold it, the newest to come first — with, on the first
    page, how many works and entries hold it."""
    where = "e.id IN (SELECT id FROM title_values_v1 WHERE field = ? AND value = ?)"
    if kind_where(kind, "e"):
        where += f" AND {kind_where(kind, 'e')}"
    extra = None
    if not cursor:
        n = index.select("SELECT COUNT(DISTINCT e.id) AS works, COUNT(*) AS entries FROM entry_cards_v2 e WHERE "
                         + where + _FIRST_OF_LABEL, [field, value_])[0]
        extra = {"works": n["works"], "entries": n["entries"]}
    return _keyset(index, where + _FIRST_OF_LABEL, [field, value_], cursor, limit, extra)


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
        rows = index.select(
            "SELECT t.id, t.type, t.rating, t.fav, t.started, t.finished, t.touched,"
            " json_extract(c.card, '$.authors') AS authors,"
            " MAX(e.seen) AS seen, MAX(e.added) AS added, COUNT(e.entry) AS n"
            " FROM titles t JOIN entry_cards_v2 e ON e.id = t.id JOIN title_cards_v1 c ON c.id = t.id GROUP BY t.id")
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
        self._scores: dict[str, tuple[float, tuple[str, str] | None]] = {}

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
        held = self._scores.get(tid)
        if held is not None:
            return held
        vals = self.values.get(tid, set())
        parts = {fv: self.weight.get(fv, 0.0) * self.idf.get(fv, 1.0) for fv in vals}
        total = sum(parts.values()) / math.sqrt(len(vals) or 1)
        top = max(parts, key=lambda fv: (parts[fv], fv[0] == "authors", fv), default=None)
        if top is not None and parts[top] <= 0:
            top = None
        self._scores[tid] = (total, top)
        return total, top

    def why(self, top: tuple[str, str] | None, added: str) -> str:
        if top is None:
            return "New in the vault" if added >= self.new_since else "Something you have not tried"
        field, value = top
        if field == "authors":
            return f"By {value}, whom you follow" if top in self.followed else f"By {value}, whose work you like"
        kind = _kind_of(field)
        return f"{value}, {'an' if kind[:1] in 'aeiou' else 'a'} {kind} you like"


_vaults: weakref.WeakKeyDictionary[LibraryIndex, tuple[tuple, _Vault]] = weakref.WeakKeyDictionary()
_vaults_lock = threading.Lock()


def _vault(index: LibraryIndex, followed: set[str]) -> _Vault:
    """The index read for a ranking — kept while the index stands as it was, so
    Home, its chips and what comes next read it once between two writes; a new
    day reads it anew (what is new, and how much an opening still counts)."""
    with _vaults_lock:
        key = (index.epoch, frozenset(followed), datetime.now(timezone.utc).date())
        held = _vaults.get(index)
        if held and held[0] == key:
            return held[1]
        v = _Vault(index, followed)
        _vaults[index] = (key, v)
        return v


# ---- ranking entries ----
# Watch's unit is the entry (design/watch.md): a feed ranks episodes and
# chapters, each by its work's worth to you — what it holds, what you like —
# and a work's next entries sink a step each below the one before, so a series
# is offered in its order and does not fill the feed.

SERIES_STEP = 0.35
# (title id, entry id, its score, the value that lifted it, when it came)
Ranked = tuple[str, str, float, tuple | None, str]


def _scored(v: _Vault, rows: list, weigh: Callable[[str], tuple[float, tuple | None]],
            sink: Callable[[object], float] = lambda r: 0.0,
            drawn: Callable[[str], float] | None = None) -> tuple[list[Ranked], list[Ranked], list[Ranked]]:
    """Entries as liked (a value lifted them), outside what you like, and
    against you (rated low) — each list in the order it is offered: the liked
    by worth, the rest the newest works first, a work's entries in its order.
    `drawn`: a work's lot for this ranking — then the order is drawn, not
    sorted: a work's worth (measured against how far apart the works are) is
    how likely it comes early, the newest likelier among the rest, and the lot
    also carries what sinks it (offered before, and passed by)."""
    by_title: dict[str, list] = defaultdict(list)
    for r in rows:
        if r["id"] in v.titles:
            by_title[r["id"]].append(r)
    newest = {tid: i for i, tid in enumerate(sorted(by_title, key=lambda tid: (v.titles[tid]["added"] or "", tid),
                                                     reverse=True))}
    worth = {tid: weigh(tid) for tid in by_title}
    scale = 1.0
    if drawn:
        good = [s for s, _ in worth.values() if s > 0]
        mean = sum(good) / len(good) if good else 0.0
        scale = math.sqrt(sum((s - mean) ** 2 for s in good) / len(good)) if len(good) > 1 else 0.0
        scale = scale or 1.0
    liked: list[Ranked] = []
    rest: list[tuple[float, float, int, Ranked]] = []
    against: list[Ranked] = []
    for tid, es in by_title.items():
        s, top = worth[tid]
        lot = drawn(tid) if drawn else 0.0
        es.sort(key=lambda r: r["ord"])
        for k, r in enumerate(es):
            added = r["added"] or ""
            item = (tid, r["entry"], s / scale + lot + (1.0 if added >= v.new_since else 0.0) - SERIES_STEP * k - sink(r),
                    top, added)
            if top is not None:
                liked.append(item)
            elif s >= 0:
                rest.append((-sink(r), lot - math.log1p(newest[tid]) - SERIES_STEP * k, -k, item))
            else:
                against.append(item)
    liked.sort(key=lambda x: (-x[2], x[0], x[1]))
    against.sort(key=lambda x: (-x[2], x[0], x[1]))
    # what sinks least, then the newest works, a work's entries in its order among the others'
    rest.sort(key=lambda x: x[:3], reverse=True)
    return liked, [x[3] for x in rest], against


def _varied(liked: list[Ranked], outside: list[Ranked], v: _Vault) -> Iterable[Ranked]:
    """The ranking kept various, as far as it is asked for: no more than two of
    eight cards from one person — each of a work's people counts, a work with
    none counts as itself — and one in eight from outside what you like, so the
    feed is not a mirror. A card that keeps the rule is looked for a little way
    down the ranking; when none does, the one whose people are the least shown
    goes. With nothing yet to go on, the newest of each kind in turns, kept
    various the same way."""
    if not liked:
        by_type: dict[str, deque] = defaultdict(deque)
        for r in outside:
            by_type[v.titles[r[0]]["type"]].append(r)
        queues = list(by_type.values())
        turns: list[Ranked] = []
        while any(queues):
            turns += [q.popleft() for q in queues if q]
        liked, outside = turns, []
    window: deque[tuple[str, ...]] = deque()
    shown: Counter[str] = Counter()

    def keys(r: Ranked) -> tuple[str, ...]:
        return tuple(v.authors.get(r[0]) or [f"\0{r[0]}"])
    rest = deque(outside)
    taken = [False] * len(liked)
    head, left, n = 0, len(liked), 0
    while left or rest:
        if rest and (not left or (n + 1) % OUTSIDE_EVERY == 0):
            pick = rest.popleft()
        else:
            while taken[head]:
                head += 1
            best, load, i, looked = -1, 0, head, 0
            while i < len(liked) and looked < LOOK_AHEAD:
                if not taken[i]:
                    most = max(shown[p] for p in keys(liked[i]))
                    if most < SAME_PERSON:
                        best = i
                        break
                    if best < 0 or most < load:
                        best, load = i, most
                    looked += 1
                i += 1
            taken[best] = True
            left -= 1
            pick = liked[best]
        if len(window) == OUTSIDE_EVERY - 1:
            shown.subtract(window.popleft())
        window.append(keys(pick))
        shown.update(window[-1])
        n += 1
        yield pick


def _narrowed(chip: str) -> tuple[str, list]:
    """A chip's narrowing of the entries (as `e`): a kind of work, or a value."""
    if chip.startswith("t:"):
        return " AND e.type = ?", [chip[2:]]
    if chip.startswith("v:"):
        field, _, value = chip[2:].partition(":")
        return " AND e.id IN (SELECT id FROM title_values_v1 WHERE field = ? AND value = ?)", [field, value]
    return "", []


# ---- Home: recommendations, and the chips over them ----

def home(index: LibraryIndex, followed: set[str], chip: str = "", cursor: str = "", limit: int = PAGE,
         only: Callable[[], set[str] | None] = lambda: None, *, drawn: bool = True, seed: int | None = None,
         remember: bool = True) -> str:
    """Recommendations: episodes and chapters you have not seen, each with why
    it is offered. The chips: `continue` (what you are in, by its next entry),
    `new` (what came lately), a kind (`t:<type>`), a value (`v:<field>:<value>`).
    `only`: the titles a selection (the library's filters) holds, asked when
    a ranking is made.

    Each Home is drawn anew (`drawn`, `seed`): what is closer to what you like
    is likelier to come early, never sure to — and a work Home offered before
    and you did not open since sinks. What each page offers is noted in the
    index (`remember`)."""
    if chip == "new":
        return _new(index, cursor, limit, only())  # a keyset feed: each page asks again
    if chip == "continue":
        def going() -> list[Pick]:
            v = _vault(index, followed)
            within = only()
            ids = sorted((tid for tid in v.titles if v.started(tid) and not v.titles[tid]["finished"]
                          and (within is None or tid in within)),
                         key=lambda tid: (v.titles[tid]["seen"] or "", tid), reverse=True)
            return [(tid, "", {}) for tid in ids]
        kept, token, offset = _ranked(going, cursor)
        return _page_of(index, kept, token, offset, limit, fallback=False)

    def offered() -> Iterator[Pick]:
        v = _vault(index, followed)
        liked, outside, against = _home_ranked(index, v, chip, only(), drawn, seed)
        return _home_picks(v, liked, outside, against)
    kept, token, offset = _ranked(offered, cursor, "home")
    return _page_of(index, kept, token, offset, limit, unseen=True,
                    took=(lambda titles: _note_offered(index, followed, titles)) if remember else None)


def _home_ranked(index: LibraryIndex, v: _Vault, chip: str, within: set[str] | None, drawn: bool,
                 seed: int | None) -> tuple[list[Ranked], list[Ranked], list[Ranked]]:
    narrow, params = _narrowed(chip)
    rows = index.select(f"SELECT {_LABELLED} FROM entry_cards_v2 e WHERE 1 = 1" + narrow, params)
    labels = [r for r in _labels(rows) if not r["seen"] and not r["done"] and (within is None or r["id"] in within)]
    if not drawn:
        return _scored(v, labels, v.score)
    return _scored(v, labels, v.score, drawn=_lots(index, v, seed))


def _lots(index: LibraryIndex, v: _Vault, seed: int | None) -> Callable[[str], float]:
    """A lot for each work in a ranking drawn anew — less for one offered lately
    and passed by."""
    rng = random.Random(seed)
    before = _offered_before(index)
    lots: dict[str, float] = {}

    def lot(tid: str) -> float:
        if tid not in lots:
            times, last = before.get(tid, (0.0, ""))
            if (v.titles[tid]["seen"] or "") > last:
                times = 0.0  # opened since: what it was offered before is forgiven
            lots[tid] = -math.log(-math.log(rng.random() or 1e-12)) - PASSED_BY * min(times, PASSED_MOST)
        return lots[tid]
    return lot


def _home_picks(v: _Vault, liked: list[Ranked], outside: list[Ranked], against: list[Ranked]) -> Iterator[Pick]:
    for tid, entry, _, top, added in itertools.chain(_varied(liked, outside, v), against):
        yield tid, entry, {"why": v.why(top, added)}


# What Home, and the list of what comes next, offered: a count a work fading by
# half every few days, made anew when it was opened since — kept in the index, a
# tuning signal of its own.

def _faded(n: float, at: str, now: datetime) -> float:
    try:
        days = (now - datetime.fromisoformat(at)).total_seconds() / 86400
    except (ValueError, TypeError):
        return 0.0
    return n * 0.5 ** (max(0.0, days) / PASSED_HALF_DAYS) if math.isfinite(n) else 0.0


def _offered_before(index: LibraryIndex) -> dict[str, tuple[float, str]]:
    """How often each work was offered lately (faded), and when it last was."""
    now = datetime.now(timezone.utc)
    try:
        rows = index.offered()
    except sqlite3.Error:
        return {}  # nothing to go on: a Home drawn as if for the first time
    return {r["id"]: (_faded(r["n"], r["at"], now), r["at"]) for r in rows}


def _note_offered(index: LibraryIndex, followed: set[str], titles: list[str]) -> None:
    v = _vault(index, followed)
    now = datetime.now(timezone.utc)

    def count(tid: str, n: float, at: str) -> float:
        opened = v.titles[tid]["seen"] if tid in v.titles else ""
        return 1.0 if (opened or "") > at else round(_faded(n, at, now) + 1, 3)
    try:
        index.note_offered(titles, now.isoformat(timespec="milliseconds"), count,
                           (now - timedelta(days=PASSED_FORGOT)).isoformat(timespec="milliseconds"))
    except sqlite3.Error:
        pass  # what was offered only tunes the next one: a page is not refused for it


def chips(index: LibraryIndex, followed: set[str], many: int = 8) -> dict:
    """What Home's chips offer: the kinds of work the vault holds, and the values
    that weigh most in what you like."""
    v = _vault(index, followed)
    types: Counter[str] = Counter(r["type"] for r in v.titles.values() if r["type"])
    liked = sorted(((fv, w * v.idf.get(fv, 1.0)) for fv, w in v.weight.items() if w > 0), key=lambda x: (-x[1], x[0]))
    return {"types": [{"v": t, "n": n} for t, n in sorted(types.items(), key=lambda x: (-x[1], x[0]))],
            "values": [{"field": f, "value": val} for (f, val), _ in liked[:many]]}


def favourites(index: LibraryIndex, kind: str = "", cursor: str = "", limit: int = PAGE) -> str:
    """The favourite works, each by its next entry of the kind asked — the last
    changed first."""
    narrow = f" AND {kind_where(kind, 'e')}" if kind_where(kind, "e") else ""

    def marked() -> list[Pick]:
        rows = index.select("SELECT t.id FROM titles t WHERE t.fav = 1 AND EXISTS (SELECT 1 FROM entry_cards_v2 e"
                            f" WHERE e.id = t.id{narrow}) ORDER BY t.touched DESC, t.id")
        return [(r["id"], "", {"whole": True}) for r in rows]
    kept, token, offset = _ranked(marked, cursor)
    return _page_of(index, kept, token, offset, limit, kind=kind)


# ---- what comes next, beside the stage ----

def related(index: LibraryIndex, followed: set[str], title_id: str, chip: str = "", cursor: str = "",
            limit: int = PAGE, entry_id: str = "", only: Callable[[], set[str] | None] = lambda: None,
            same_type: bool = False, *, drawn: bool = True, seed: int | None = None, remember: bool = True) -> str:
    """What comes next beside an entry: the same kind (an episode beside an
    episode, a chapter beside a chapter), then the closer to its work the
    likelier to come early — what it shares with this one, the same people
    first, a rarer value before a common one, and what you like — while what you
    have seen sinks. Drawn anew for each entry it stands beside, as Home is, and
    a work offered lately and passed by sinks (`drawn`, `seed`, `remember`): a
    sorted list would be the same few beside every work alike. The chips:
    `unseen`, a value (`v:<field>:<value>`); `only`: a selection's titles;
    `same_type`: works of this one's type alone."""
    def close() -> Iterator[Pick]:
        v = _vault(index, followed)
        if title_id not in v.titles:
            raise NoSuchTitle(title_id)
        near, against = _close_ranked(index, v, title_id, entry_id, chip, only(), same_type,
                                      _lots(index, v, seed) if drawn else None)
        return _close_picks(v, near, against)
    kept, token, offset = _ranked(close, cursor)
    return _page_of(index, kept, token, offset, limit,
                    took=(lambda titles: _note_offered(index, followed, titles)) if remember else None)


def _close_ranked(index: LibraryIndex, v: _Vault, title_id: str, entry_id: str, chip: str,
                  within: set[str] | None, same_type: bool,
                  drawn: Callable[[str], float] | None) -> tuple[list[Ranked], list[Ranked]]:
    mine = v.values.get(title_id, set())
    here = index.select("SELECT kind FROM entry_cards_v2 WHERE id = ? AND (entry = ? OR ? = '') ORDER BY ord LIMIT 1",
                        [title_id, entry_id, entry_id])
    kind = here[0]["kind"] if here else ""

    def weigh(tid: str) -> tuple[float, tuple | None]:
        shared = mine & v.values.get(tid, set())
        top = max(shared, key=lambda fv: (fv[0] == "authors", v.idf.get(fv, 1.0), fv), default=None)
        near = sum(v.idf.get(fv, 1.0) * (2 if fv[0] == "authors" else 1) for fv in shared)
        return near + 0.3 * v.score(tid)[0], top
    narrow, params = _narrowed(chip)
    if same_type:
        narrow, params = narrow + " AND e.type = ?", [*params, v.titles[title_id]["type"]]
    rows = index.select(f"SELECT {_LABELLED} FROM entry_cards_v2 e WHERE e.id != ?" + narrow, [title_id, *params])
    labels = [r for r in _labels(rows) if (within is None or r["id"] in within)
              and not (chip == "unseen" and (r["seen"] or r["done"]))]
    liked, outside, against = _scored(v, labels, weigh, lambda r: (
        (8.0 if kind and r["kind"] != kind else 0.0) + (2.0 if r["seen"] or r["done"] else 0.0)), drawn)
    # closeness is the whole order here: no slot is kept for what is outside it
    return sorted([*liked, *outside], key=lambda x: (-x[2], x[0], x[1])), against


def _close_picks(v: _Vault, near: list[Ranked], against: list[Ranked]) -> Iterator[Pick]:
    for tid, entry, _, top, _ in itertools.chain(_varied(near, [], v), against):
        yield tid, entry, {"why": (f"Also by {top[1]}" if top[0] == "authors" else f"Shares {top[1]}") if top else ""}


# ---- what its maker made, beside it ----

BY_MAKER = 200  # as long as that list gets


def by_maker(index: LibraryIndex, title_id: str, entry_id: str = "") -> str:
    """Everything the author of a work made, this one among it: the work that got
    something last first, and each work's entries in their order, so that played
    down it a series begins at its beginning. An author with nothing else gives
    way to the next one, and they to the studio. `of` says whose it is and
    `entries` how many there are; when that is more than the list holds, it is
    the stretch around the entry."""
    # off the record, in the order it names them: the index's own values are a set
    named = index.select("SELECT json_extract(doc, '$.meta.authors') AS authors, json_extract(doc, '$.meta.studio')"
                         " AS studio FROM titles WHERE id = ?", [title_id])
    if not named:
        raise NoSuchTitle(title_id)
    here = index.select("SELECT num FROM entry_cards_v2 WHERE id = ? AND entry = ?", [title_id, entry_id])
    num = here[0]["num"] if here else ""
    for field, name in [(f, n) for f in ("authors", "studio") for n in json.loads(named[0][f] or "[]")]:
        rows = index.select(
            "SELECT e.id, e.entry, e.num, e.added FROM entry_cards_v2 e"
            " WHERE e.id IN (SELECT id FROM title_values_v1 WHERE field = ? AND value = ?)" + _FIRST_OF_LABEL
            + " ORDER BY e.ord", [field, name])
        came: dict[str, str] = defaultdict(str)
        for r in rows:
            came[r["id"]] = max(came[r["id"]], r["added"] or "")
        if not came.keys() - {title_id}:
            continue
        rows.sort(key=lambda r: (came[r["id"]], r["id"]), reverse=True)
        keys = [(r["id"], r["entry"]) for r in rows]
        mine = [i for i, r in enumerate(rows) if r["id"] == title_id]
        at = next((i for i in mine if rows[i]["entry"] == entry_id or (num and rows[i]["num"] == num)), mine[0] if mine else 0)
        start = max(0, min(at - BY_MAKER // 4, len(keys) - BY_MAKER))
        shown = keys[start:start + BY_MAKER]
        cards = _cards_of(index, shown)
        return _answer(index, [(cards[k], {}) for k in shown if k in cards], "",
                       {"of": {"field": field, "value": name}, "entries": len(keys)})
    return _answer(index, [], "", {"of": None, "entries": 0})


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
        " (SELECT 1 FROM entry_cards_v2 e WHERE e.id = t.id) ORDER BY t.touched DESC LIMIT ?", [like, series])
    return {"values": [{"field": r["field"], "value": r["value"], "n": r["n"]} for r in vals],
            "series": [{"id": r["id"], "title": r["title"], "type": r["type"]} for r in works]}


def search(index: LibraryIndex, q: str, kind: str = "", unseen: bool = False, recent: bool = False,
           cursor: str = "", limit: int = PAGE, only: Callable[[], set[str] | None] = lambda: None) -> str:
    """Entries by their own name, their work's names, its people and the values
    it holds (a tag, a genre): a work found so by its next entry of what was
    asked, an entry named so by itself — the work's name first, its people and
    values next, entries last (or the newest first, `recent`). The value whose
    name matches best leads the first page. `only`: a selection's titles, the
    ones it looks among."""
    q = q.strip()
    if not q:
        return _answer(index, [], "")
    narrow = (f" AND {kind_where(kind, 'e')}" if kind_where(kind, "e") else "") + (_LABEL_UNSEEN if unseen else "")
    kept_to = False

    def found() -> list[Pick]:
        nonlocal kept_to
        among = only()
        kept_to = among is not None
        like, esc = _like(q), " ESCAPE '\\'"
        rows = index.select(
            "WITH held AS (SELECT DISTINCT id FROM title_values_v1 WHERE field IN (SELECT value FROM json_each(?))"
            f" AND value LIKE ?{esc})"
            f" SELECT {_LABELLED}, json_extract(e.card, '$.title') LIKE ?{esc} AS own,"
            f" CASE WHEN t.title LIKE ?{esc} THEN 0 WHEN t.title LIKE ?{esc} THEN 1"
            f" WHEN t.people LIKE ?{esc} OR t.id IN (SELECT id FROM held) THEN 2 ELSE 3 END AS how"
            " FROM entry_cards_v2 e JOIN titles t ON t.id = e.id"
            f" WHERE (t.title LIKE ?{esc} OR t.people LIKE ?{esc} OR t.id IN (SELECT id FROM held)"
            f" OR json_extract(e.card, '$.title') LIKE ?{esc})" + narrow + " ORDER BY e.id, e.ord",
            [json.dumps(_taste_fields()), like, like, like[1:], like, like, like, like, like])
        works: dict[str, list] = defaultdict(list)
        for r in rows:
            if among is None or r["id"] in among:
                works[r["id"]].append(r)
        hits: list[tuple[int, str, Pick]] = []
        for tid, rs in works.items():
            if rs[0]["how"] < 3:  # the work: by its next label not read through, as everywhere
                labels = _labels(rs)
                r = next((x for x in labels if not x["done"]), labels[0])
                hits.append((rs[0]["how"], max(x["added"] for x in rs), (tid, r["entry"], {})))
            else:
                named: dict[str, object] = {}  # a label found in several translations, once
                for r in rs:
                    if r["own"]:
                        named.setdefault(r["num"] or r["entry"], r)
                hits += [(3, r["added"], (tid, r["entry"], {})) for r in named.values()]
        hits.sort(key=lambda x: x[1], reverse=True)  # the newest first…
        if not recent:
            hits.sort(key=lambda x: x[0])  # …within how it matched
        return [pick for _, _, pick in hits]
    kept, token, offset = _ranked(found, cursor)
    extra = {}
    if not offset and not kind and not unseen and not kept_to:
        top = suggest(index, q, values=1, series=0)["values"]
        extra["value"] = top[0] if top else None
    return _page_of(index, kept, token, offset, limit, extra=extra)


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
